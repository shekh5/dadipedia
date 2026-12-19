"""DynamoDB: one item per recipe in andaaz_recipes (partition key recipe_id).
Float <-> Decimal conversion lives in backend/app/ddb.py (shared with the tests)."""

from __future__ import annotations

import boto3

from backend.app.ddb import item_to_recipe, recipe_to_item
from backend.app.models import Recipe
from backend.aws.config import REGION, TABLE

_table = boto3.resource("dynamodb", region_name=REGION).Table(TABLE)


def put_recipe(recipe: Recipe) -> None:
    _table.put_item(Item=recipe_to_item(recipe))


def get_recipe(recipe_id: str) -> Recipe | None:
    item = _table.get_item(Key={"recipe_id": recipe_id}).get("Item")
    return item_to_recipe(item) if item else None


def update_status(recipe_id: str, status: str) -> None:
    """Change only the status attribute (no read-modify-write of the whole item)."""
    _table.update_item(
        Key={"recipe_id": recipe_id},
        UpdateExpression="SET #s = :s",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": status},
    )
