"""Exercise only the Compose project's published loopback endpoint with fresh data."""
import gzip
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlencode
import json
import re
import secrets
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
VERSION = json.loads((ROOT / "upstream.lock.json").read_text())["schema_version"]


def compose(*args):
    return subprocess.check_output(["docker", "compose", *args], cwd=ROOT, text=True).strip()


def manage(*args):
    return json.loads(compose("exec", "-T", "api", "php", "/opt/folioport/account.php", *args))


def account():
    name = "test_" + secrets.token_hex(6)
    record = manage(name)
    record["username"] = name
    if not record["key"] or not record["userID"]:
        raise ValueError("Account creation failed")
    return record


class APIBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        address = compose("port", "api", "80")
        if not re.fullmatch(r"127\.0\.0\.1:[0-9]+", address):
            raise RuntimeError("Expected a published loopback port")
        cls.port = int(address.split(":")[1])

    def api(self, method, resource, *, who=None, body=None, status=(200,), headers=None):
        request_headers = {"Zotero-API-Version": "3", **(headers or {})}
        if who:
            request_headers["Zotero-API-Key"] = who["key"]
        if body is not None:
            request_headers["Content-Type"] = "application/json"
            body = json.dumps(body).encode()
        # Direct connection only. Never send credentials through proxies or redirects.
        conn = HTTPConnection("127.0.0.1", self.port, timeout=12)
        try:
            conn.request(method, resource, body, request_headers)
            result = conn.getresponse()
            data = result.read()
            if result.getheader("Content-Encoding") == "gzip":
                data = gzip.decompress(data)
            path = "/keys/sessions" if resource.startswith("/keys/sessions") else resource
            self.assertIn(result.status, status, f"{method} {path} returned {result.status}")
            payload = json.loads(data) if result.status in (200, 201) and data else None
            return payload, result.headers
        finally:
            conn.close()


class SyncTest(APIBase):
    def test_api_contract(self):
        data, headers = self.api("GET", "/itemTypes")
        self.assertIn("book", [entry["itemType"] for entry in data])
        self.assertEqual(headers["Zotero-API-Version"], "3")
        self.assertEqual(headers["Zotero-Schema-Version"], str(VERSION))
        self.assertEqual(self.api("GET", "/schema")[0]["version"], VERSION)
        gzipped, gz_headers = self.api("GET", "/schema", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(gz_headers["Content-Encoding"], "gzip")
        self.assertEqual(gzipped["version"], VERSION)
        self.api("GET", "/keys/current", status=(400, 403))
        self.api("GET", "/keys/current?key=example", status=(400,))
        self.api("GET", "/local/download", status=(403,))
        self.api("GET", "/.env", status=(404,))

    def test_collection_membership(self):
        owner = account()
        root = f"/users/{owner['userID']}"
        result, _ = self.api("POST", root + "/collections", who=owner,
                             body=[{"name": "Shared reading list"}])
        collection = result["successful"]["0"]["key"]
        item = {"itemType": "journalArticle", "title": "Paper", "collections": [collection]}
        result, _ = self.api("POST", root + "/items", who=owner, body=[item])
        members, _ = self.api("GET", root + f"/collections/{collection}/items", who=owner)
        self.assertEqual([entry["key"] for entry in members], [result["successful"]["0"]["key"]])

    def test_device_permissions_and_revocation(self):
        desktop = account()
        name = desktop["username"]
        phone = manage(name, "issue", "手机", "write")
        reader = manage(name, "issue", "Reader", "read")
        self.assertTrue(len({device["key"] for device in [desktop, phone, reader]}) == 3)

        listing = manage(name, "list")
        self.assertEqual(len(listing), 3)
        for row in listing:
            self.assertEqual(set(row), {"keyID", "name", "dateAdded", "accessMode"})
        self.assertEqual({row["name"]: row["accessMode"] for row in listing},
                         {"FolioPort development": "write", "手机": "write", "Reader": "read"})

        items = f"/users/{desktop['userID']}/items"
        body = [{"itemType": "book", "title": "One library, two devices"}]
        created, _ = self.api("POST", items, who=phone, body=body)
        url = items + "/" + created["successful"]["0"]["key"]
        for device in [desktop, reader]:
            item, _ = self.api("GET", url, who=device)
            self.assertEqual(item["data"]["title"], body[0]["title"])
        self.api("POST", items, who=reader, body=body, status=(403,))

        other = account()
        key_id = str(phone["keyID"])
        with self.assertRaises(subprocess.CalledProcessError):
            manage(other["username"], "revoke", key_id)
        self.api("GET", url, who=phone)
        self.assertEqual(manage(name, "revoke", key_id), {"revoked": phone["keyID"]})
        self.api("GET", "/keys/current", who=phone, status=(403,))
        self.api("GET", url, who=phone, status=(403,))
        self.api("GET", url, who=desktop)
        self.api("GET", url, who=reader)
        self.assertEqual(len(manage(name, "list")), 2)

    def test_local_login(self):
        owner = account()
        password = secrets.token_urlsafe(32)
        cmd = ["docker", "compose", "exec", "-T", "api", "php",
               "/opt/folioport/account.php", owner["username"], "passwd"]
        subprocess.run(cmd, input=password.encode(), check=True, cwd=ROOT,
                       stdout=subprocess.DEVNULL)
        origin = f"http://127.0.0.1:{self.port}"

        def begin(body=None):
            start, _ = self.api("POST", "/keys/sessions", body=body, status=(201,),
                                headers={"User-Agent": "Mozilla/5.0 (X11; Linux) Zotero/9"})
            token = start["sessionToken"]
            self.assertTrue(start["loginURL"] == origin + "/login?session=" + token)
            return token

        def form(token, status, *, user=None, secret=None, source=origin):
            conn = HTTPConnection("127.0.0.1", self.port, timeout=12)
            try:
                if user is None:
                    conn.request("GET", "/login?session=" + token)
                else:
                    data = urlencode({"session": token, "username": user, "password": secret})
                    conn.request("POST", "/login", data,
                                 {"Origin": source, "Content-Type": "application/x-www-form-urlencoded"})
                response = conn.getresponse()
                html = response.read().decode()
                self.assertEqual(response.status, status)
                self.assertIn("no-store", response.getheader("Cache-Control", ""))
                self.assertTrue(password not in html and owner["key"] not in html)
                return html
            finally:
                conn.close()

        token = begin()
        poll = "/keys/sessions/" + token
        self.assertTrue('name="session" value="' + token + '"' in form(token, 200))
        form(token, 403, user=owner["username"], secret=password, source="https://example.invalid")
        form(token, 401, user=owner["username"], secret="wrong")
        self.assertEqual(self.api("GET", poll)[0]["status"], "pending")
        message = form(token, 200, user=owner["username"], secret=password)
        result, headers = self.api("GET", poll)
        self.assertIn("no-store", headers.get("Cache-Control", ""))
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["username"], owner["username"])
        self.assertEqual(result["userID"], owner["userID"])
        self.assertTrue(result["apiKey"] not in message and result["apiKey"] != owner["key"])
        device = {"key": result["apiKey"]}
        identity, _ = self.api("GET", "/keys/current", who=device)
        self.assertTrue(identity["access"]["user"]["write"])
        form(token, 409, user=owner["username"], secret=password)
        self.assertEqual(len(manage(owner["username"], "list")), 2)
        items = f"/users/{owner['userID']}/items"
        created, _ = self.api("POST", items, who=device, body=[{"itemType": "book", "title": "Login"}])
        item, _ = self.api("GET", items + "/" + created["successful"]["0"]["key"], who=owner)
        self.assertEqual(item["data"]["title"], "Login")

        # Initial personal sync reads used by a desktop client.
        root = f"/users/{owner['userID']}"
        self.api("GET", "/keys/current?includeEmails=1", who=device)
        self.api("GET", root + "/groups?format=versions", who=device)
        _, setting_headers = self.api("GET", root + "/settings", who=device)
        self.assertIsNotNone(setting_headers["Last-Modified-Version"])
        for kind in ("collections", "searches", "items"):
            self.api("GET", root + f"/{kind}?format=versions", who=device)
        self.api("GET", root + "/deleted?since=0", who=device)
        self.api("DELETE", "/keys/current", who=device, status=(204,))
        self.api("GET", "/keys/current", who=device, status=(403,))
        self.api("GET", items, who=owner)

        other = begin({"userID": account()["userID"]})
        form(other, 409, user=owner["username"], secret=password)
        cancelled = begin({"userID": owner["userID"]})
        self.api("DELETE", "/keys/sessions/" + cancelled, status=(204,))
        form(cancelled, 409, user=owner["username"], secret=password)
        self.api("GET", "/keys/sessions/" + cancelled + "/info", status=(404,))
        # Pre-existing API keys cannot be elevated through the new-device flow.
        tied, _ = self.api("POST", "/keys/sessions", who=owner, status=(201,))
        form(tied["sessionToken"], 409, user=owner["username"], secret=password)
        self.assertEqual(len(manage(owner["username"], "list")), 1)
        self.api("POST", "/keys/sessions/complete", body={}, status=(404,))

    def test_personal_library(self):
        owner = account()
        user = owner["userID"]
        identity, _ = self.api("GET", "/keys/current", who=owner)
        self.assertEqual(identity["userID"], user)
        self.assertTrue(identity["access"]["user"]["write"])
        root = f"/users/{user}"
        items = root + "/items"
        _, before = self.api("GET", items + "?format=versions", who=owner)
        original = before["Last-Modified-Version"]
        book = {"itemType": "book", "title": "A test book 文献", "tags": [{"tag": "sample"}]}
        result, after = self.api("POST", items, who=owner, body=[book],
                                 headers={"If-Unmodified-Since-Version": original})
        self.assertEqual(len(result["successful"]), 1)
        record = result["successful"]["0"]
        key = record["key"]
        version = int(after["Last-Modified-Version"])
        self.assertGreater(version, int(original))
        versions, _ = self.api("GET", items + "?format=versions&since=" + original, who=owner)
        self.assertEqual(versions[key], version)
        url = items + "/" + key
        saved, _ = self.api("GET", url, who=owner)
        self.assertEqual(saved["data"]["title"], book["title"])
        self.assertTrue(saved["links"]["self"]["href"].startswith(f"http://127.0.0.1:{self.port}/"))
        self.api("GET", url, who=account(), status=(403, 404))
        self.api("PATCH", url, body={"title": "New title"}, who=owner, status=(204,),
                 headers={"If-Unmodified-Since-Version": str(version)})
        self.api("PATCH", url, body={"title": "Stale edit"}, who=owner, status=(412,),
                 headers={"If-Unmodified-Since-Version": str(version)})
        changed, _ = self.api("GET", url, who=owner)
        self.assertEqual(changed["data"]["title"], "New title")
        self.api("DELETE", url, who=owner, status=(204,),
                 headers={"If-Unmodified-Since-Version": str(changed["version"])})
        deleted, _ = self.api("GET", root + f"/deleted?since={version}", who=owner)
        self.assertIn(key, deleted["items"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
