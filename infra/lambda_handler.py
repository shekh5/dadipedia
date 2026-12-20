"""AWS Lambda entry point: runs the team's FastAPI app (backend/app/main.py) through Mangum.

infra/scripts/build_lambda.py copies this file and backend/ into infra/build/, so inside
Lambda the task root holds lambda_handler.py + backend/ and `import backend.app.main` works.

Two kinds of events:
  Function URL request  -> FastAPI via Mangum (returns in < 1 s for /process)
  {"dadipedia_pipeline"} -> the long Transcribe + Bedrock run, started by /process as an async
                            (InvocationType=Event) self-invoke so the HTTP response isn't held open
"""
import json
import logging
import os

import boto3
from mangum import Mangum

from backend.app import pipeline
from backend.app.main import app

logging.getLogger().setLevel(logging.INFO)
_lambda = boto3.client("lambda", region_name=os.getenv("AWS_REGION", "ap-south-1"))  # Lambda sets AWS_REGION


def _start_async(recipe_id: str, job: str) -> None:
    _lambda.invoke(
        FunctionName=os.environ["AWS_LAMBDA_FUNCTION_NAME"],
        InvocationType="Event",
        Payload=json.dumps({"dadipedia_pipeline": {"recipe_id": recipe_id, "job": job}}).encode(),
    )


pipeline.ASYNC_RUNNER = _start_async
_asgi = Mangum(app, lifespan="off")


def handler(event, context):
    job = event.get("dadipedia_pipeline") if isinstance(event, dict) else None
    if job:
        recipe = pipeline.run_pipeline(pipeline.real_backend(), job["recipe_id"], job["job"])
        return {"recipe_id": recipe.recipe_id, "status": recipe.status.value}
    return _asgi(event, context)
