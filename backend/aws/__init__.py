"""AWS clients (owner: AWS infra). Used by backend/app/pipeline.py real_backend().

- s3.py         presigned_put(key, content_type), presigned_get(key), read_json(key), put_json(key, data)
- transcribe.py start_job(job_name, media_key), job_status(job_name) -> (state, transcript_key),
                transcribe_question(audio_key) -> str, custom vocabulary helpers
- dynamo.py     put_recipe(recipe), get_recipe(recipe_id), update_status(recipe_id, status)

Settings (config.py): AWS_REGION, S3_BUCKET, DDB_TABLE, TRANSCRIBE_CONFIG from .env.
"""
