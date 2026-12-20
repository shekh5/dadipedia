# infra: AWS setup for Dadipedia

Region: **ap-south-1**. Every command below works in PowerShell and Git Bash. Run from the repo root.
Pick one bucket name for the team, for example `dadipedia-media-<yourteam>` (the IAM policy allows `dadipedia-*`), and put it in `.env` as `S3_BUCKET` (table: `DDB_TABLE`).

## 1. IAM (once)
Create a customer-managed policy from `infra/iam-policy.json` and attach it to each member's IAM user (console: IAM → Policies → Create → JSON).
Cost: free.

## 2. S3 bucket and DynamoDB table (quick way, no AWS CLI)
`python infra/scripts/setup_aws.py` does steps 2 and 3 below with boto3, and is safe to re-run.

## 2a. S3 bucket: private, CORS, lifecycle
Cost: ~$0.03/month for a few videos; requests cost fractions of a cent.
```
aws s3api create-bucket --bucket dadipedia-media-yourteam --region ap-south-1 --create-bucket-configuration LocationConstraint=ap-south-1
aws s3api put-public-access-block --bucket dadipedia-media-yourteam --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-cors --bucket dadipedia-media-yourteam --cors-configuration file://infra/cors.json
aws s3api put-bucket-lifecycle-configuration --bucket dadipedia-media-yourteam --lifecycle-configuration file://infra/lifecycle.json
```
Check: `aws s3api get-bucket-cors --bucket dadipedia-media-yourteam`.
When the frontend gets an Amplify URL, add it to `AllowedOrigins` in `cors.json` and run `put-bucket-cors` again.

## 3. DynamoDB table (on-demand)
Cost: effectively $0 at hackathon volume (pay per request, 25 GB free storage).
```
aws dynamodb create-table --table-name andaaz_recipes --attribute-definitions AttributeName=recipe_id,AttributeType=S --key-schema AttributeName=recipe_id,KeyType=HASH --billing-mode PAY_PER_REQUEST --region ap-south-1
```

## 4. Transcribe custom vocabulary
Cost: vocabulary is free; jobs cost ~$0.024 per audio minute (3-min video ≈ $0.07).
```
python -m backend.aws.transcribe vocab           # wait until vocab-status says READY (a few minutes)
python -m backend.aws.transcribe vocab-status
```

## 5. Pick the better Transcribe config
Upload a test video, then run both configs and compare:
```
aws s3 cp dadi.mp4 s3://dadipedia-media-yourteam/videos/test_gajar.mp4
python -m backend.aws.transcribe run videos/test_gajar.mp4 A
python -m backend.aws.transcribe run videos/test_gajar.mp4 B
# each run prints its transcripts/... key; compare them:
python infra/scripts/compare_transcripts.py transcripts/<job-A>.json transcripts/<job-B>.json
```
Set `TRANSCRIBE_CONFIG=A` or `B` in `.env` with the winner.

Re-encode phone videos first so the browser can seek inside them:
`ffmpeg -i in.mp4 -c:v libx264 -preset fast -crf 26 -c:a aac -movflags +faststart out.mp4`

## 6. Bedrock check
```
python infra/scripts/bedrock_check.py --list
python infra/scripts/bedrock_check.py
```
If every model says `Operation not allowed`, the account itself is blocked (Free plan / unverified). Use a fully activated account, or keep `MOCK_MODE=true` for frontend work.

## 7. Deploy the backend (SAM → Lambda Function URL)
Needs the AWS SAM CLI (no Docker: the build script downloads Linux wheels). Cost: Lambda free tier covers the demo.
```
python infra/scripts/build_lambda.py
sam deploy -t infra/template.yaml --guided --stack-name dadipedia --region ap-south-1 --capabilities CAPABILITY_IAM --parameter-overrides BucketName=<your S3_BUCKET>
```
The `ApiUrl` output goes into `frontend/.env` as `VITE_API_URL`.
Known limit: `POST /recipes/{id}/process` runs Transcribe + the agent as a FastAPI background task, which under Lambda
finishes inside the same request, so that call takes 1–3 minutes (timeout is 600 s). The frontend should not block on it.
If the package is too big or the deploy fails, run the backend locally (`uvicorn backend.app.main:app`): scored the same.

## 8. Frontend on Amplify Hosting
Cost: build minutes and hosting are within free tier for a demo.
1. Amplify console → Create new app → GitHub → this repo, branch `main`.
2. App root: `frontend`. Build settings are read from `amplify.yml` in the repo root (monorepo format).
3. Environment variable `VITE_API_URL` = the Lambda `ApiUrl`.
4. After the first deploy, add the Amplify URL to `infra/cors.json` and to the SAM `AllowedOrigins` parameter, then redeploy both.

## Voice questions: batch vs streaming
Voice questions use **batch** Transcribe (MediaRecorder → S3 → job), 10–30 s per question.
Transcribe streaming does support hi-IN, so lower latency is possible later, but it needs a WebSocket/HTTP2 client in the browser with signed credentials (Cognito), which is out of scope.

## Deploy without SAM or the AWS CLI (boto3 only)

1. Attach `infra/iam-deploy-policy.json` to the deploying IAM user (in addition to `iam-policy.json`).
   It only allows the `dadipedia-api` function, the `dadipedia-api-role` role, Amplify Hosting and CORS on `dadipedia-*` buckets.
2. `python infra/scripts/build_lambda.py` (Linux wheels, no Docker; about 27 MB zipped)
3. `python infra/scripts/deploy.py backend`: IAM role, Lambda `dadipedia-api` (python3.12, 1024 MB, 600 s), public Function URL
4. `python infra/scripts/deploy.py frontend`: builds Vite with the API URL, deploys it to Amplify Hosting (https), adds the site to S3 CORS
5. Run either again to update. URLs are kept in `infra/build/deploy-state.json`.

**Cost:** Lambda and the Function URL stay inside the free tier at demo scale. Amplify Hosting costs a few cents.
Transcribe (about $0.10 for a 4-minute video) and Bedrock Nova Pro (about $0.01 per recipe) cost the same as locally.

**Why the Lambda invokes itself:** `/process` starts the 1–3 minute Transcribe and agent run as an async
(`InvocationType=Event`) invocation of the same function. Run as a FastAPI background task, it would keep the HTTP
response open under Mangum until the whole pipeline finished. Retries are set to 0 so a failure never starts a second pipeline.
