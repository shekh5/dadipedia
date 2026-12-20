"""S3: presigned URLs for the browser, and small JSON reads/writes for the backend."""

from __future__ import annotations

import json

import boto3
from botocore.config import Config

from backend.aws.config import BUCKET, REGION

# SigV4 + regional endpoint: presigned URLs work in ap-south-1 right after the bucket is created
# (the global endpoint can redirect for new buckets, which breaks browser PUTs).
_s3 = boto3.client(
    "s3",
    region_name=REGION,
    endpoint_url=f"https://s3.{REGION}.amazonaws.com",
    config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
)


def presigned_put(key: str, content_type: str = "video/mp4", expires: int = 900) -> str:
    """URL the browser PUTs a file to. The PUT must send the same Content-Type (it is signed)."""
    return _s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": BUCKET, "Key": key, "ContentType": content_type},
        ExpiresIn=expires,
    )


def presigned_get(key: str, expires: int = 3600) -> str:
    """URL the <video> tag plays; S3 serves Range requests, so seeking works."""
    return _s3.generate_presigned_url("get_object", Params={"Bucket": BUCKET, "Key": key}, ExpiresIn=expires)


def read_json(key: str):
    return json.loads(_s3.get_object(Bucket=BUCKET, Key=key)["Body"].read())


def put_json(key: str, data) -> None:
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    _s3.put_object(Bucket=BUCKET, Key=key, Body=body, ContentType="application/json")


def s3_uri(key: str) -> str:
    return f"s3://{BUCKET}/{key}"
