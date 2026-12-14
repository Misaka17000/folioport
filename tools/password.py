"""Set a local browser-login password without shell history or process arguments."""
import argparse
from getpass import getpass
from pathlib import Path
import subprocess
import sys


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username", help="Existing local FolioPort account")
    args = parser.parse_args()
    if not sys.stdin.isatty():
        raise SystemExit("Run this command from a private interactive terminal.")
    password = getpass("New local password (15 characters minimum): ")
    if password != getpass("Confirm password: "):
        raise SystemExit("Passwords differ. No change made.")
    subprocess.run(
        ["docker", "compose", "exec", "-T", "api", "php", "/opt/folioport/account.php",
         args.username, "passwd"],
        input=password.encode("utf-8"), cwd=Path(__file__).resolve().parents[1], check=True,
    )
