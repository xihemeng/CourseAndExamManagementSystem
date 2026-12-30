"""Prepare the local Gate 1 services. Run from a checkout with Docker Desktop open."""

import re
import secrets
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STAFF_KEYS = ("SEED_ADMIN_PASSWORD", "SEED_TEACHER1_PASSWORD", "SEED_TEACHER2_PASSWORD")


def prepare_env() -> None:
    path = ROOT / ".env"
    if path.exists():
        existing = path.read_text(encoding="utf-8")
        if "REPLACE_" in existing:
            raise SystemExit("Replace the placeholders in .env before starting Docker.")
        missing = [
            key
            for key in STAFF_KEYS
            if not re.search(rf"(?m)^\s*(?:export\s+)?{key}\s*=", existing)
        ]
        if missing:
            with path.open("a", encoding="utf-8") as file:
                file.write(
                    "\n" + "".join(f"{key}={secrets.token_urlsafe(18)}\n" for key in missing)
                )
            print("Added missing staff credentials to .env", flush=True)
        print("Keeping existing .env", flush=True)
        return

    template = (ROOT / ".env.example").read_text(encoding="utf-8")
    # One password for the role, including both connection URLs.
    config = template.replace("REPLACE_DB_PASSWORD", secrets.token_hex(24))
    config = config.replace("REPLACE_JWT_SECRET", secrets.token_hex(32))
    config = config.replace("REPLACE_SEED_PASSWORD", secrets.token_urlsafe(18))
    for key in STAFF_KEYS:
        config = config.replace("REPLACE_" + key, secrets.token_urlsafe(18))
    with path.open("x", encoding="utf-8") as file:
        file.write(config)
    print("Created .env with local credentials", flush=True)


def compose(*args: str) -> str:
    result = subprocess.run(
        ["docker", "compose", *args],
        cwd=ROOT,
        check=True,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    return result.stdout.strip()


def sql(database: str, statement: str) -> str:
    return compose(
        "exec",
        "-T",
        "db",
        "psql",
        "-X",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        "exam",
        "-d",
        database,
        "-Atc",
        statement,
    )


def main() -> None:
    prepare_env()
    compose("up", "-d", "--wait", "--wait-timeout", "120", "db", "redis")
    print(compose("ps", "--format", "{{.Service}}: {{.State}} ({{.Health}}) {{.Ports}}"))

    exists = sql("exam", "SELECT 1 FROM pg_database WHERE datname = 'exam_test';")
    if exists == "1":
        print("exam_test already exists, skipping createdb")
    else:
        compose("exec", "-T", "db", "createdb", "-U", "exam", "exam_test")
        print("Created exam_test")

    for database in ("exam", "exam_test"):
        sql(database, "CREATE EXTENSION IF NOT EXISTS vector;")
        version = sql(database, "SELECT extversion FROM pg_extension WHERE extname = 'vector';")
        if not version:
            raise SystemExit(f"{database}: vector extension is missing")
        print(f"{database}: vector {version}")

    reply = compose("exec", "-T", "redis", "redis-cli", "ping")
    if reply != "PONG":
        raise SystemExit(f"Unexpected Redis reply: {reply}")
    print(f"Redis: {reply}")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode) from error
