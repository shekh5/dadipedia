"""Regenerate contracts/recipe.schema.json from the Pydantic models.

    python -m backend.app.export_schema
"""
import json
from pathlib import Path

from backend.app.models import AskRequest, AskResponse, Recipe

OUT = Path(__file__).resolve().parents[2] / "contracts" / "recipe.schema.json"

schema = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Dadipedia contracts",
    "description": "Generated from backend/app/models.py. Do not edit by hand.",
    "Recipe": Recipe.model_json_schema(),
    "AskRequest": AskRequest.model_json_schema(),
    "AskResponse": AskResponse.model_json_schema(),
}
OUT.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"wrote {OUT}")
