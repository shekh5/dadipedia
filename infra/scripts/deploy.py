"""Deploy Dadipedia with boto3 only (no SAM, no AWS CLI, no Docker).

    python infra/scripts/deploy.py backend    # Lambda + public Function URL  -> prints API URL
    python infra/scripts/deploy.py frontend   # Vite build -> Amplify Hosting (https) -> prints site URL
    python infra/scripts/deploy.py all

What it creates (idempotent: running again updates in place):
  IAM role      dadipedia-api-role   Lambda's own permissions: our bucket, our table, Transcribe,
                                     Bedrock, and invoking itself (async pipeline runs)
  Lambda        dadipedia-api        python3.12, 1024 MB, 600 s, code zip uploaded via our S3 bucket
  Function URL  public (AuthType NONE, demo only), CORS handled by FastAPI
  Amplify app   dadipedia            manual deploy (zip upload), branch "main", https URL
  S3 CORS       adds the Amplify origin so browser uploads and thumbnails work from the site

Cost at demo scale: Lambda and Function URL are inside the free tier (1M requests, 400k GB-s per
month); Amplify Hosting is ~$0.023/GB stored + $0.15/GB served (a few cents). Transcribe and
Bedrock cost the same per recipe as when running locally.

The deployer's IAM user needs infra/iam-deploy-policy.json attached (in addition to iam-policy.json).
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.aws import config  # noqa: E402  (loads .env: region, bucket, table, keys)

FUNCTION = "dadipedia-api"
ROLE = "dadipedia-api-role"
APP = "dadipedia"
BRANCH = "main"
REGION = config.REGION
STATE = ROOT / "infra" / "build" / "deploy-state.json"  # remembers URLs between runs (gitignored)

iam = boto3.client("iam")
lam = boto3.client("lambda", region_name=REGION)
s3 = boto3.client("s3", region_name=REGION)
sts = boto3.client("sts")


def state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(**kw) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({**state(), **kw}, indent=2))


# ---------------- backend ----------------

def role_arn(account: str) -> str:
    trust = {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Principal": {"Service": "lambda.amazonaws.com"}, "Action": "sts:AssumeRole"}]}
    try:
        arn = iam.get_role(RoleName=ROLE)["Role"]["Arn"]
    except iam.exceptions.NoSuchEntityException:
        print(f"Creating IAM role {ROLE}")
        arn = iam.create_role(RoleName=ROLE, AssumeRolePolicyDocument=json.dumps(trust),
                              Description="Dadipedia Lambda")["Role"]["Arn"]
        iam.attach_role_policy(RoleName=ROLE,
                               PolicyArn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole")
    policy = {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject"],
         "Resource": f"arn:aws:s3:::{config.BUCKET}/*"},
        {"Effect": "Allow", "Action": ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Scan"],
         "Resource": f"arn:aws:dynamodb:{REGION}:{account}:table/{config.TABLE}"},
        {"Effect": "Allow", "Action": ["transcribe:StartTranscriptionJob", "transcribe:GetTranscriptionJob",
                                       "transcribe:GetVocabulary"], "Resource": "*"},
        {"Effect": "Allow", "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream",
                                       "bedrock:GetInferenceProfile"], "Resource": "*"},
        {"Effect": "Allow", "Action": "lambda:InvokeFunction",
         "Resource": f"arn:aws:lambda:{REGION}:{account}:function:{FUNCTION}"},
    ]}
    iam.put_role_policy(RoleName=ROLE, PolicyName="dadipedia-api", PolicyDocument=json.dumps(policy))
    return arn


def zip_build() -> bytes:
    build = ROOT / "infra" / "build"
    if not (build / "lambda_handler.py").exists():
        raise SystemExit("Run first: python infra/scripts/build_lambda.py")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in build.rglob("*"):
            if f.is_file() and f.name != "deploy-state.json" and "__pycache__" not in f.parts:
                z.write(f, f.relative_to(build).as_posix())
    return buf.getvalue()


def env_vars(frontend_origin: str) -> dict:
    return {
        "S3_BUCKET": config.BUCKET, "DDB_TABLE": config.TABLE,
        "BEDROCK_MODEL_ID": os.getenv("BEDROCK_MODEL_ID", "apac.amazon.nova-pro-v1:0"),
        "TRANSCRIBE_CONFIG": config.TRANSCRIBE_CONFIG, "VOCAB_NAME": config.VOCAB_NAME,
        "FRONTEND_ORIGIN": frontend_origin, "MOCK_MODE": "false",
    }


def wait_ready() -> None:
    for _ in range(60):
        c = lam.get_function_configuration(FunctionName=FUNCTION)
        if c.get("State") == "Active" and c.get("LastUpdateStatus") in ("Successful", None):
            return
        if c.get("LastUpdateStatus") == "Failed" or c.get("State") == "Failed":
            raise SystemExit(f"Lambda update failed: {c.get('LastUpdateStatusReason') or c.get('StateReason')}")
        time.sleep(3)


def deploy_backend() -> str:
    account = sts.get_caller_identity()["Account"]
    arn = role_arn(account)
    code = zip_build()
    key = "deploy/dadipedia-api.zip"
    print(f"Uploading {len(code) / 1e6:.0f} MB package to s3://{config.BUCKET}/{key}")
    s3.put_object(Bucket=config.BUCKET, Key=key, Body=code)
    origin = state().get("site_url", "http://localhost:5173")
    try:
        lam.get_function(FunctionName=FUNCTION)
        print(f"Updating Lambda {FUNCTION}")
        lam.update_function_code(FunctionName=FUNCTION, S3Bucket=config.BUCKET, S3Key=key)
        wait_ready()
        lam.update_function_configuration(FunctionName=FUNCTION, Environment={"Variables": env_vars(origin)})
    except lam.exceptions.ResourceNotFoundException:
        print(f"Creating Lambda {FUNCTION}")
        for attempt in range(10):  # a brand-new role takes a few seconds to become assumable
            try:
                lam.create_function(
                    FunctionName=FUNCTION, Runtime="python3.12", Role=arn, Handler="lambda_handler.handler",
                    Code={"S3Bucket": config.BUCKET, "S3Key": key}, Timeout=600, MemorySize=1024,
                    Architectures=["x86_64"], Environment={"Variables": env_vars(origin)},
                    Description="Dadipedia API (FastAPI + Strands on Bedrock)")
                break
            except lam.exceptions.InvalidParameterValueException as e:
                if "role" not in str(e).lower() or attempt == 9:
                    raise
                time.sleep(5)
    wait_ready()
    lam.put_function_event_invoke_config(FunctionName=FUNCTION, MaximumRetryAttempts=0)  # no double pipelines

    try:
        url = lam.get_function_url_config(FunctionName=FUNCTION)["FunctionUrl"]
    except lam.exceptions.ResourceNotFoundException:
        url = lam.create_function_url_config(FunctionName=FUNCTION, AuthType="NONE")["FunctionUrl"]
    for sid, action, extra in [("public-url", "lambda:InvokeFunctionUrl", {"FunctionUrlAuthType": "NONE"}),
                               ("public-url-invoke", "lambda:InvokeFunction", {})]:
        try:
            lam.add_permission(FunctionName=FUNCTION, StatementId=sid, Action=action, Principal="*", **extra)
        except lam.exceptions.ResourceConflictException:
            pass  # already there
    url = url.rstrip("/")
    save(api_url=url)
    print(f"API: {url}  (health: {url}/health)")
    return url


# ---------------- frontend ----------------

def deploy_frontend() -> str:
    amp = boto3.client("amplify", region_name=REGION)
    api = state().get("api_url")
    if not api:
        raise SystemExit("Deploy the backend first (its URL goes into the frontend build).")
    print(f"Building frontend with VITE_API_URL={api}")
    env = {**os.environ, "VITE_API_URL": api, "VITE_USE_MOCK": "0"}
    subprocess.run("npm run build", cwd=ROOT / "frontend", env=env, check=True, shell=True)

    apps = [a for a in amp.list_apps()["apps"] if a["name"] == APP]
    app = apps[0] if apps else amp.create_app(name=APP, platform="WEB", description="Dadipedia frontend")["app"]
    app_id = app["appId"]
    try:
        amp.get_branch(appId=app_id, branchName=BRANCH)
    except amp.exceptions.NotFoundException:
        amp.create_branch(appId=app_id, branchName=BRANCH)

    buf = io.BytesIO()
    dist = ROOT / "frontend" / "dist"
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in dist.rglob("*"):
            if f.is_file():
                z.write(f, f.relative_to(dist).as_posix())
    dep = amp.create_deployment(appId=app_id, branchName=BRANCH)
    req = urllib.request.Request(dep["zipUploadUrl"], data=buf.getvalue(), method="PUT",
                                 headers={"Content-Type": "application/zip"})
    urllib.request.urlopen(req, timeout=120).read()
    amp.start_deployment(appId=app_id, branchName=BRANCH, jobId=dep["jobId"])
    for _ in range(60):
        status = amp.get_job(appId=app_id, branchName=BRANCH, jobId=dep["jobId"])["job"]["summary"]["status"]
        if status in ("SUCCEED", "FAILED", "CANCELLED"):
            break
        time.sleep(3)
    if status != "SUCCEED":
        raise SystemExit(f"Amplify deployment {status}")

    site = f"https://{BRANCH}.{app['defaultDomain']}"
    save(site_url=site)
    allow_origin(site)
    # the API's CORS allow-list gets the site origin too
    lam.update_function_configuration(FunctionName=FUNCTION, Environment={"Variables": env_vars(site)})
    print(f"Site: {site}")
    return site


def allow_origin(origin: str) -> None:
    """Add the site to the bucket's CORS rule (browser PUT uploads + video frames for thumbnails)."""
    rules = s3.get_bucket_cors(Bucket=config.BUCKET)["CORSRules"]
    if origin not in rules[0]["AllowedOrigins"]:
        rules[0]["AllowedOrigins"].append(origin)
        s3.put_bucket_cors(Bucket=config.BUCKET, CORSConfiguration={"CORSRules": rules})
        print(f"S3 CORS now allows {origin}")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what not in ("backend", "frontend", "all"):
        raise SystemExit(__doc__)
    if what in ("backend", "all"):
        deploy_backend()
    if what in ("frontend", "all"):
        deploy_frontend()
