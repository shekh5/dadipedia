"""One place to choose the Bedrock model, so switching Nova <-> Claude is a .env change."""
import os

from dotenv import load_dotenv
from strands.models import BedrockModel

load_dotenv()


def get_model(temperature: float = 0.2) -> BedrockModel:
    model_id = os.getenv("BEDROCK_MODEL_ID")
    if not model_id:
        raise RuntimeError(
            "Set BEDROCK_MODEL_ID in .env (copy it from Bedrock console -> Model catalog -> model page)"
        )
    return BedrockModel(
        model_id=model_id,
        region_name=os.getenv("AWS_REGION", "ap-south-1"),
        temperature=temperature,
    )
