"""Recipe <-> DynamoDB item conversion.

boto3's DynamoDB resource rejects Python floats ("Float types are not supported.
Use Decimal types instead"), and our recipe is full of float timestamps. Going
through JSON with parse_float=Decimal converts every float in one pass, and keeps
the exact decimal text (30.2 stays 30.2, no 30.199999...).

The AWS client (backend/aws/) should call recipe_to_item before put_item and
item_to_recipe after get_item.
"""
from __future__ import annotations

import json
from decimal import Decimal

from backend.app.models import Recipe


def recipe_to_item(recipe: Recipe) -> dict:
    # exclude_none: DynamoDB does not need explicit nulls, and the presigned
    # video_url is per request, so it is never stored.
    data = recipe.model_dump(mode="json", exclude_none=True, exclude={"video_url"})
    return json.loads(json.dumps(data), parse_float=Decimal)


def _undecimal(obj):
    if isinstance(obj, Decimal):
        return int(obj) if obj == obj.to_integral_value() else float(obj)
    if isinstance(obj, list):
        return [_undecimal(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _undecimal(v) for k, v in obj.items()}
    return obj


def item_to_recipe(item: dict) -> Recipe:
    return Recipe.model_validate(_undecimal(item))
