"""app — top-level package for the Intent-to-Commerce Engine backend.

Loads .env from the project root exactly once, before any sub-module reads
environment variables (gateway, Bedrock, DynamoDB, S3, etc.).

python-dotenv is used with:
  - dotenv_path discovered by searching upward from this file's location
    (no hardcoded absolute path)
  - override=False so a variable already set in the shell is never overwritten
    (CI / production values take precedence over the .env file)
"""

from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv

# Walk upward from this file (app/__init__.py) to find the first .env file.
# For the normal layout:
#   problem 1/
#     .env                ← found here
#     app/__init__.py     ← this file
# Path(__file__).parent.parent resolves to "problem 1/".
# Using find_dotenv() would also work, but a single explicit parent search is
# simpler, faster, and avoids scanning unrelated directories.
_env_path = Path(__file__).parent.parent / ".env"

load_dotenv(dotenv_path=_env_path, override=False)
