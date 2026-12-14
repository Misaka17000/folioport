"""Exercise only the Compose project's published loopback endpoint with fresh data."""
import gzip
from http.client import HTTPConnection
from pathlib import Path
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


class SyncTest(unittest.TestCase):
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
            self.assertIn(result.status, status, f"{method} {resource} returned {result.status}")
            payload = json.loads(data) if result.status == 200 and data else None
            return payload, result.headers
        finally:
            conn.close()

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
        self.api("GET", "/users/1/items/ABCDEFGH/file", status=(404,))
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
