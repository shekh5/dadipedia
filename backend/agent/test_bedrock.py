"""Smoke test: can we reach Bedrock through Strands, and does structured output work?

    python -m backend.agent.test_bedrock
"""
from pydantic import BaseModel
from strands import Agent

from backend.agent.config import get_model


class Greeting(BaseModel):
    hindi: str
    english: str


def main() -> None:
    agent = Agent(model=get_model())
    print("Plain call:", agent("Ek word mein namaste bolo."))
    result = agent(
        "Give 'good morning' in Hindi (Roman script) and English.", structured_output_model=Greeting
    ).structured_output
    print("Structured output:", result.model_dump())


if __name__ == "__main__":
    main()
