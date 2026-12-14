"""Report upstream changes without fetching objects, changing locks, or deploying."""
import subprocess

from prepare import SOURCES, read_lock


def main():
    lock = read_lock()
    for key in ("dataserver", "schema"):
        url = "https://github.com/" + SOURCES[key]
        remote = subprocess.check_output(
            ["git", "ls-remote", "--exit-code", url + ".git", "HEAD"], text=True, timeout=30
        ).split()[0]
        current = lock[key]
        if current == remote:
            print(f"{key}: up to date at {current[:12]}")
        else:
            print(f"{key}: review {url}/compare/{current}...{remote}")


if __name__ == "__main__":
    main()
