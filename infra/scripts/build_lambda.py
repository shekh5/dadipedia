"""Build the Lambda package in infra/build/ without Docker.

Usage (from the repo root):  python infra/scripts/build_lambda.py
Then:                         sam deploy -t infra/template.yaml --guided   (see infra/README.md step 7)

It copies backend/ (code only) and infra/lambda_handler.py, then pip-installs
backend/requirements.txt + mangum as Linux x86_64 / Python 3.12 wheels, so it works
from Windows. pytest and boto3 are skipped: Lambda already ships boto3, tests aren't needed.
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "infra" / "build"
SKIP_REQS = {"pytest", "boto3"}
EXTRA_REQS = ["mangum>=0.19"]


def requirements() -> list[str]:
    lines = (ROOT / "backend" / "requirements.txt").read_text().splitlines()
    reqs = [l.strip() for l in lines if l.strip() and not l.startswith("#")]
    keep = [r for r in reqs if r.split("[")[0].split(">")[0].split("=")[0].split("<")[0].strip() not in SKIP_REQS]
    return keep + EXTRA_REQS


def main() -> None:
    if BUILD.exists():
        shutil.rmtree(BUILD)
    BUILD.mkdir(parents=True)
    shutil.copytree(ROOT / "backend", BUILD / "backend",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "tests", ".pytest_cache"))
    shutil.copy(ROOT / "infra" / "lambda_handler.py", BUILD / "lambda_handler.py")

    cmd = [sys.executable, "-m", "pip", "install", "--quiet", "--target", str(BUILD),
           "--platform", "manylinux2014_x86_64", "--implementation", "cp", "--python-version", "3.12",
           "--only-binary=:all:", "--upgrade", *requirements()]
    print("Installing:", " ".join(requirements()))
    subprocess.run(cmd, check=True)

    size = sum(f.stat().st_size for f in BUILD.rglob("*") if f.is_file()) / 1e6
    print(f"Built {BUILD} ({size:.0f} MB unzipped; Lambda limit is 250 MB)")


if __name__ == "__main__":
    main()
