"""Check that our AWS account can call a Bedrock model.

Usage (from the repo root):
    python infra/scripts/bedrock_check.py          # one test call with BEDROCK_MODEL_ID
    python infra/scripts/bedrock_check.py --list   # list model / inference-profile IDs you can use

Reads AWS_REGION and BEDROCK_MODEL_ID from the environment (or a .env file in the repo root).
"""

import os
import sys
import time

import boto3
from botocore.exceptions import ClientError, NoCredentialsError

try:  # optional: load .env if python-dotenv is installed
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

REGION = os.getenv("AWS_REGION", "ap-south-1")
MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "")


def list_ids() -> None:
    """Print inference profiles (needed for Claude) and on-demand text models in this region."""
    bedrock = boto3.client("bedrock", region_name=REGION)

    print(f"Inference profiles in {REGION} (use these IDs for Claude):")
    for p in bedrock.list_inference_profiles()["inferenceProfileSummaries"]:
        print(f"  {p['inferenceProfileId']:<60} {p['status']}")

    print(f"\nOn-demand text models in {REGION}:")
    models = bedrock.list_foundation_models(byOutputModality="TEXT", byInferenceType="ON_DEMAND")
    for m in models["modelSummaries"]:
        print(f"  {m['modelId']}")


def test_call() -> None:
    if not MODEL_ID:
        sys.exit("Set BEDROCK_MODEL_ID first (run with --list to see options).")

    client = boto3.client("bedrock-runtime", region_name=REGION)
    print(f"Calling {MODEL_ID} in {REGION} ...")
    start = time.time()
    resp = client.converse(
        modelId=MODEL_ID,
        messages=[{"role": "user", "content": [{"text": "Reply in one short Hinglish line: gajar ka halwa mein doodh kab daalte hain?"}]}],
        inferenceConfig={"maxTokens": 60, "temperature": 0.2},
    )
    text = resp["output"]["message"]["content"][0]["text"]
    usage = resp["usage"]
    print(f"OK in {time.time() - start:.1f}s")
    print(f"Answer: {text.strip()}")
    print(f"Tokens: in={usage['inputTokens']} out={usage['outputTokens']}")


if __name__ == "__main__":
    try:
        list_ids() if "--list" in sys.argv else test_call()
    except NoCredentialsError:
        sys.exit("No AWS credentials found. Put AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY in .env.")
    except ClientError as e:
        err = e.response["Error"]
        print(f"FAILED: {err['Code']}: {err['Message']}")
        if err["Code"] == "AccessDeniedException":
            print("-> IAM user lacks bedrock:InvokeModel, or the Anthropic use-case form is not submitted yet.")
        elif "Operation not allowed" in err["Message"]:
            print("-> Account-level block: check the account plan (Free vs Paid) or open an AWS Support case.")
        elif err["Code"] == "ValidationException":
            print("-> Wrong model ID. Claude needs an inference profile ID (run with --list).")
        sys.exit(1)
