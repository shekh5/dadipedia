"""Create the S3 bucket and DynamoDB table with boto3 (no AWS CLI needed). Safe to run again.

Usage (from the repo root):  python infra/scripts/setup_aws.py
Reads S3_BUCKET, DDB_TABLE, AWS_REGION from .env. Creates:
  - private S3 bucket (block public access ON), CORS from infra/cors.json, lifecycle from infra/lifecycle.json
  - DynamoDB table, partition key recipe_id (string), on-demand billing
"""

import json
import sys
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

INFRA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(INFRA.parent))
from backend.aws.config import BUCKET, REGION, TABLE  # noqa: E402


def setup_bucket(s3) -> None:
    try:
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
        print(f"S3: created bucket {BUCKET}")
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code == "BucketAlreadyOwnedByYou":
            print(f"S3: bucket {BUCKET} already exists (yours)")
        elif code == "BucketAlreadyExists":
            sys.exit(f"S3: the name {BUCKET} is taken by another AWS account. Pick another S3_BUCKET in .env.")
        else:
            raise
    s3.put_public_access_block(Bucket=BUCKET, PublicAccessBlockConfiguration={
        "BlockPublicAcls": True, "IgnorePublicAcls": True, "BlockPublicPolicy": True, "RestrictPublicBuckets": True})
    s3.put_bucket_cors(Bucket=BUCKET, CORSConfiguration=json.loads((INFRA / "cors.json").read_text()))
    s3.put_bucket_lifecycle_configuration(Bucket=BUCKET, LifecycleConfiguration=json.loads((INFRA / "lifecycle.json").read_text()))
    print("S3: public access blocked, CORS and lifecycle set")


def setup_table(ddb) -> None:
    try:
        ddb.create_table(
            TableName=TABLE,
            AttributeDefinitions=[{"AttributeName": "recipe_id", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "recipe_id", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
        )
        print(f"DynamoDB: creating table {TABLE} ...")
        ddb.get_waiter("table_exists").wait(TableName=TABLE)
        print(f"DynamoDB: table {TABLE} is ACTIVE")
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceInUseException":
            raise
        print(f"DynamoDB: table {TABLE} already exists")


if __name__ == "__main__":
    if not BUCKET:
        sys.exit("Set S3_BUCKET in .env first.")
    try:
        setup_bucket(boto3.client("s3", region_name=REGION))
        setup_table(boto3.client("dynamodb", region_name=REGION))
    except ClientError as e:
        err = e.response["Error"]
        sys.exit(f"FAILED: {err['Code']}: {err.get('Message', '')}\n-> Attach infra/iam-policy.json to your IAM user.")
