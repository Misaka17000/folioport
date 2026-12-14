"""Materialize a pinned, unpatched upstream tree without leaking local configuration."""
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / ".build"
SOURCES = {
    "dataserver": "zotero/dataserver",
    "schema": "zotero/zotero-schema",
    "zend": "zendframework/zf1",
}


def read_lock(path=ROOT / "upstream.lock.json"):
    lock = json.loads(path.read_text())
    for key in SOURCES:
        if not re.fullmatch("[0-9a-f]{40}", lock[key]):
            raise ValueError(f"{key} must be pinned to a full commit hash")
    if type(lock["schema_version"]) is not int or lock["schema_version"] < 1:
        raise ValueError("Expected a positive schema version")
    return lock


def materialize(key, sha, destination):
    directory = ROOT / ".cache" / key
    directory.mkdir(parents=True, exist_ok=True)
    git = ["git", "-C", str(directory)]
    if not (directory / ".git").is_dir():
        subprocess.run([*git, "init", "-q"], check=True)
    if subprocess.run([*git, "cat-file", "-e", sha + "^{commit}"],
                      stderr=subprocess.DEVNULL).returncode:
        subprocess.run([*git, "fetch", "-q", "--depth=1", "--no-tags",
                        f"https://github.com/{SOURCES[key]}.git", sha], check=True)
    paths = {"schema": ["schema.json"], "zend": ["library/Zend", "LICENSE.txt"]}
    with (destination / f"{key}.tar").open("wb") as tar:
        subprocess.run([*git, "archive", "--format=tar", sha, *paths.get(key, [])],
                       stdout=tar, check=True)
    if key == "dataserver":
        sql = destination / "sql"
        sql.mkdir()
        for name in ["master", "shard", "coredata", "triggers", "ids"]:
            (sql / f"{name}.sql").write_bytes(subprocess.check_output(
                [*git, "show", f"{sha}:misc/{name}.sql"]))
    if key == "schema":
        return json.loads(subprocess.check_output([*git, "show", f"{sha}:schema.json"]))["version"]


def main():
    lock = read_lock()
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
        working = Path(tmp)
        for key in SOURCES:
            print(f"Preparing {SOURCES[key]} @ {lock[key][:12]}", flush=True)
            version = materialize(key, lock[key], working)
            if key == "schema" and version != lock["schema_version"]:
                raise ValueError(f"Expected schema {lock['schema_version']}, got {version}")
        (working / "version").write_text(str(lock["schema_version"]) + "\n")
        for src in working.rglob("*"):
            if src.is_file():
                target = BUILD / src.relative_to(working)
                target.parent.mkdir(exist_ok=True)
                src.replace(target)


if __name__ == "__main__":
    main()
