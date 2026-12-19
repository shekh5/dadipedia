"""AWS Lambda entry point: runs the team's FastAPI app (backend/app/main.py) through Mangum.

infra/scripts/build_lambda.py copies this file and backend/ into infra/build/, so inside
Lambda the task root holds lambda_handler.py + backend/ and `import backend.app.main` works.
"""

from mangum import Mangum

from backend.app.main import app

handler = Mangum(app, lifespan="off")
