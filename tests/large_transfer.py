"""Opt-in streaming boundary test. Use a disposable FolioPort project with 6 GiB free."""
import hashlib
from http.client import HTTPConnection
import os
import secrets
import unittest

import content
from smoke import compose


@unittest.skipUnless(os.environ.get("FP_TEST_2GIB") == "1", "set FP_TEST_2GIB=1 in a disposable stack")
class Transfers(content.ContentBase):
    def test_quota(self):
        # Simulate other data in this newly created disposable library only.
        size = 100 * 1024**3
        user = int(self.owner["userID"])
        def usage(n):
            sql = ("UPDATE fp_shard.shardLibraries AS s "
                   "JOIN fp_master.users AS u USING(libraryID) "
                   f"SET s.storageUsage={n} WHERE u.userID={user} "
                   f"AND u.username='{self.owner['username']}'")
            compose("exec", "-T", "db", "sh", "-c",
                    'MYSQL_PWD="$MYSQL_PASSWORD" mysql -ufolio -h127.0.0.1 -e "$1"', "sh", sql)

        first, second = self.attachment(), self.attachment("two.pdf")
        data = secrets.token_bytes(100)
        meta = dict(filename="sample.pdf", filesize=100, md5=content.md5(data), mtime=1760000000000)
        transferred = False
        try:
            usage(size - 99)
            self.form(first, meta, 413)
            usage(size - 100)
            ticket = self.form(first, meta)
            second_ticket = self.form(second, meta)
            self.transfer(ticket, data)
            self.form(first, {"upload": ticket["uploadKey"]}, 204)
            transferred = True
            self.form(second, {"upload": second_ticket["uploadKey"]}, 413)
            self.request("GET", f"{self.items}/{second}/file", 404, who=self.owner)
            self.form(second, meta, 413)
            # A same-sized replacement at the limit should be permitted.
            replacement = dict(meta, md5=content.md5(secrets.token_bytes(100)))
            self.assertIn("uploadKey", self.form(first, replacement, etag=meta["md5"]))
        finally:
            usage(len(data) if transferred else 0)

    def test_real_two_gib(self):
        size = 2 * 1024**3
        block = secrets.token_bytes(1024**2)
        md5 = hashlib.md5(usedforsecurity=False)
        expected = hashlib.sha256()
        for _ in range(2048):
            md5.update(block)
            expected.update(block)
        key = self.attachment("boundary.dat", "application/octet-stream")
        meta = dict(filename="boundary.dat", filesize=size, md5=md5.hexdigest(), mtime=1760000000000)
        self.form(key, dict(meta, filesize=size+1), 413)
        ticket = self.form(key, meta)
        prefix = ticket["prefix"].encode()
        suffix = ticket["suffix"].encode()
        conn = HTTPConnection("127.0.0.1", self.port, timeout=600)
        try:
            conn.putrequest("POST", self.local(ticket["url"]))
            conn.putheader("Content-Type", ticket["contentType"])
            conn.putheader("Content-Length", str(len(prefix) + size + len(suffix)))
            conn.endheaders()
            conn.send(prefix)
            for _ in range(2048):
                conn.send(block)
            conn.send(suffix)
            reply = conn.getresponse()
            self.assertEqual(reply.status, 201)
            reply.read()
        finally:
            conn.close()
        self.form(key, {"upload": ticket["uploadKey"]}, 204)
        _, headers = self.request("GET", f"{self.items}/{key}/file", 302, who=self.owner)
        self.assertEqual(int(headers["Zotero-File-Size"]), size)
        url = self.local(headers["Location"])
        received = hashlib.sha256()
        conn = HTTPConnection("127.0.0.1", self.port, timeout=600)
        try:
            conn.request("GET", url)
            reply = conn.getresponse()
            self.assertEqual(reply.status, 200)
            self.assertEqual(int(reply.getheader("Content-Length")), size)
            while chunk := reply.read(1024**2):
                received.update(chunk)
        finally:
            conn.close()
        self.assertEqual(received.hexdigest(), expected.hexdigest())
        tail, _ = self.request("GET", url, 206, headers={"Range": "bytes=-4096"})
        self.assertTrue(tail == block[-4096:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
