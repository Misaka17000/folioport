"""Initialize only a new development deployment, without rotating existing secrets."""
from pathlib import Path
import os
import secrets


def initialize(path):
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        print("Keeping existing .env")
        return
    with os.fdopen(fd, "w") as out:
        out.write("FP_PORT=18791\n")
        for name in ("FP_ROOT_PASSWORD", "FP_DB_PASSWORD", "FP_SECRET"):
            out.write(f"{name}={secrets.token_hex(32)}\n")
    print("Initialized .env for local development")


if __name__ == "__main__":
    initialize(Path(__file__).resolve().parents[1] / ".env")
