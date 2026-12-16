"""Exercise both multipart upload protocols and real attachment/annotation records."""
import hashlib
from http.client import HTTPConnection
import io
import json
import secrets
import unittest
from urllib.parse import urlencode, urlsplit
import zipfile

from smoke import APIBase, account, manage


def md5(data):
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


class ContentBase(APIBase):
    def setUp(self):
        self.new_library()

    def new_library(self):
        self.owner = account()
        self.root = f"/users/{self.owner['userID']}"
        self.items = self.root + "/items"
        self.book = self.create(itemType="book", title="Test library")

    def create(self, **record):
        response, _ = self.api("POST", self.items, body=[record], who=self.owner)
        if not response["successful"]:
            self.fail(str(response["failed"])[:300])
        return response["successful"]["0"]["key"]

    def attachment(self, name="sample.pdf", mime="application/pdf"):
        return self.create(itemType="attachment", linkMode="imported_file", parentItem=self.book,
                           title=name, filename=name, contentType=mime)

    def request(self, method, path, status, body=None, headers=None, who=None):
        headers = dict(headers or {})
        if who:
            headers["Zotero-API-Key"] = who["key"]
            headers["Zotero-API-Version"] = "3"
        conn = HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            conn.request(method, path, body, headers)
            response = conn.getresponse()
            data = response.read()
            self.assertEqual(response.status, status, f"{method} transfer status {response.status}")
            return data, response.headers
        finally:
            conn.close()

    def local(self, url):
        parts = urlsplit(url)
        self.assertTrue(parts.scheme == "http" and parts.netloc == f"127.0.0.1:{self.port}")
        return parts.path + ("?" + parts.query if parts.query else "")

    def form(self, key, fields, status=200, who=None, etag=None):
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        headers.update({"If-Match": etag} if etag else {"If-None-Match": "*"})
        body, _ = self.request("POST", f"{self.items}/{key}/file", status,
                               urlencode(fields), headers, who or self.owner)
        return json.loads(body) if body and status == 200 else None

    def transfer(self, ticket, data, status=201):
        if "params" in ticket:
            boundary = "----FolioPort" + secrets.token_hex(8)
            prefix = "".join(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
                             for k, v in ticket["params"].items())
            prefix += f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="payload"\r\n\r\n'
            suffix = f"\r\n--{boundary}--\r\n"
            ctype = "multipart/form-data; boundary=" + boundary
        else:
            prefix, suffix, ctype = (ticket[k] for k in ["prefix", "suffix", "contentType"])
        self.request("POST", self.local(ticket["url"]), status,
                     prefix.encode() + data + suffix.encode(), {"Content-Type": ctype})

    def download(self, key, data, compressed="No"):
        _, headers = self.request("GET", f"{self.items}/{key}/file", 302, who=self.owner)
        self.assertEqual(headers["Zotero-File-Compressed"], compressed)
        self.assertEqual(headers["Zotero-File-MD5"], md5(data))
        location = self.local(headers["Location"])
        self.assertTrue(self.request("GET", location, 200)[0] == data)
        self.assertTrue(self.request("GET", location, 206, headers={"Range": "bytes=1-5"})[0] == data[1:6])
        self.request("GET", location, 416, headers={"Range": "bytes=999999999-"})
        self.request("GET", location + "a", 403)
        self.request("GET", f"{self.items}/{key}/file", 404, who=account())


class Content(ContentBase):
    def test_authorization_limits(self):
        item = self.attachment()
        limit = 2 * 1024**3
        meta = dict(filename="large.pdf", filesize=limit, md5=md5(secrets.token_bytes(64)),
                    mtime=1740000000000)
        self.form(item, dict(meta, filesize=limit + 1), 413)
        self.assertIn("uploadKey", self.form(item, meta))

    def test_pdf_and_fulltext(self):
        key = self.attachment()
        other = self.attachment("copy.pdf")
        data = b"%PDF-1.4\n" + secrets.token_bytes(1024) + b"\n%%EOF\n"
        meta = dict(filename="sample.pdf", filesize=len(data), md5=md5(data), mtime=1740000000000)
        reader = manage(self.owner["username"], "issue", "Viewer", "read")
        self.form(key, meta, 403, reader)
        ticket = self.form(key, meta)
        self.transfer(ticket, data[:-1] + b"?", 422)
        self.transfer(ticket, data)
        registration = {"upload": ticket["uploadKey"]}
        self.form(other, registration, 400)
        self.form(key, registration, 204)
        self.download(key, data)
        self.form(key, meta, 412)
        self.assertEqual(self.form(other, dict(meta, filename="copy.pdf"))["exists"], 1)
        self.download(other, data)
        changed = data + b"\n"
        update = dict(meta, md5=md5(changed), filesize=len(changed), mtime=1740000000500)
        ticket = self.form(key, update, etag=md5(data))
        self.transfer(ticket, changed)
        self.form(key, {"upload": ticket["uploadKey"]}, 204, etag=md5(data))
        self.download(key, changed)
        url = f"{self.items}/{key}/fulltext"
        for text in ["中文全文", "revised全文"]:
            payload = {"content": text, "indexedPages": 1, "totalPages": 1}
            self.api("PUT", url, who=self.owner, body=payload, status=(204,))
            result, _ = self.api("GET", url, who=self.owner)
            self.assertEqual(result, payload)
        self.assertIn(key, self.api("GET", self.root + "/fulltext?since=0", who=self.owner)[0])
        search = self.items + "?" + urlencode({"qmode": "everything", "q": "revised全文"})
        self.assertIn(key, [row["key"] for row in self.api("GET", search, who=self.owner)[0]])
        self.api("GET", url, who=account(), status=(403, 404))
        latest, _ = self.api("GET", f"{self.items}/{key}", who=self.owner)
        self.api("DELETE", f"{self.items}/{key}", who=self.owner, status=(204,),
                 headers={"If-Unmodified-Since-Version": str(latest["version"])})

    def test_snapshot(self):
        index = b"<html><body>snapshot</body></html>"
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("index.html", index)
            z.writestr("resources/style.css", b"body{color:black}")
        blob = archive.getvalue()
        key = self.attachment("index.html", "text/html")
        meta = dict(filename="index.html", filesize=len(blob), md5=md5(index), mtime=1740000000000,
                    zipMD5=md5(blob), zipFilename="snapshot.zip", params=1)
        ticket = self.form(key, meta)
        self.transfer(ticket, blob)
        self.form(key, {"upload": ticket["uploadKey"]}, 204)
        self.download(key, blob, "Yes")
        self.form(key, {"upload": ticket["uploadKey"]}, 412)
        item, _ = self.api("GET", self.items + "/" + key, who=self.owner)
        self.assertEqual(item["data"]["md5"], md5(index))
        # Knowing another account's file digest must never skip the byte transfer.
        self.new_library()
        second = self.attachment("index.html", "text/html")
        self.assertIn("uploadKey", self.form(second, meta))
        self.request("GET", f"{self.items}/{second}/file", 404, who=self.owner)

    def test_notes_annotations(self):
        html = ('<div data-schema-version="9"><p>读书笔记<strong>test</strong></p>'
                '<span data-annotation="%7B%7D" onclick="bad()">引用</span>'
                '<span style="background-color: #ffd400; position: fixed" data-citation="xyz">cite</span>'
                '<img data-attachment-key="ABCDEF24" width="100">'
                '<script>bad()</script><p>' + '词' * 21000 + '末尾</p></div>')
        note = self.create(itemType="note", parentItem=self.book, note=html)
        saved = self.api("GET", self.items + "/" + note, who=self.owner)[0]["data"]["note"]
        for value in ["读书笔记", "末尾", "data-annotation", "data-schema-version", "#ffd400", "data-citation", "ABCDEF24"]:
            self.assertTrue(value in saved, value)
        self.assertFalse("onclick" in saved or "<script" in saved or "position: fixed" in saved)
        pdf = self.attachment()
        for kind in ("highlight", "underline", "ink", "note"):
            position = {"pageIndex": 0, "rects": [[10, 20, 90, 36]]}
            extra = {}
            if kind == "ink":
                position = {"pageIndex": 0, "width": 2, "paths": [[10, 20, 15, 22, 21, 40]]}
            if kind in ("highlight", "underline"):
                extra["annotationText"] = "Selected"
            key = self.create(itemType="annotation", parentItem=pdf, annotationType=kind,
                              annotationComment="批注", annotationColor="#ffd400", annotationPageLabel="1",
                              annotationSortIndex="00000|000012|00010",
                              annotationPosition=json.dumps(position), **extra)
            result = self.api("GET", self.items + "/" + key, who=self.owner)[0]["data"]
            self.assertEqual(result["annotationType"], kind)
            self.assertEqual(result["annotationComment"], "批注")
            self.assertEqual(json.loads(result["annotationPosition"]), position)


if __name__ == "__main__":
    unittest.main(verbosity=2)
