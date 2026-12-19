"""AWS clients (owner: Member 2).

Planned modules:
- s3.py         presigned_put(key), presigned_get(key)
- transcribe.py start_job(recipe_id, s3_uri), get_job(recipe_id) -> transcript JSON
- dynamo.py     put_recipe(recipe), get_recipe(recipe_id), update_status(recipe_id, status)

Region: ap-south-1. Read settings from .env (S3_BUCKET, DDB_TABLE, AWS_REGION).
"""
