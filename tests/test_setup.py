import json
import stat
import tempfile
from pathlib import Path
import subprocess
import unittest

from tools.init import initialize
from tools.check_networks import validate_shared_loopback
from tools.prepare import read_lock


class SetupTest(unittest.TestCase):
    def test_secrets_are_private_and_stable(self):
        with tempfile.TemporaryDirectory() as temp:
            env = Path(temp) / ".env"
            initialize(env)
            original = env.read_bytes()
            self.assertEqual(stat.S_IMODE(env.stat().st_mode), 0o600)
            secrets = [line.split(b"=", 1)[1] for line in original.splitlines()[1:]]
            self.assertEqual(len(set(secrets)), 3)
            self.assertTrue(all(len(s) == 64 for s in secrets))
            initialize(env)
            self.assertTrue(env.read_bytes() == original)

    def test_lock_rejects_branch(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "lock"
            path.write_text(json.dumps(dict(read_lock(), dataserver="master")))
            with self.assertRaises(ValueError):
                read_lock(path)

    def test_existing_bridge_deployment(self):
        data = subprocess.check_output([
            "docker", "compose", "-f", "compose.yaml", "-f", "compose.loopback.yaml",
            "config", "--format", "json",
        ], text=True)
        config = json.loads(data)
        self.assertFalse(config.get("networks"))
        services = config["services"]
        validate_shared_loopback(services)
        services["redis"]["command"][2] = "0.0.0.0"
        with self.assertRaises(ValueError):
            validate_shared_loopback(services)

    def test_published_ports(self):
        data = subprocess.check_output(
            ["docker", "compose", "config", "--format", "json"], text=True)
        services = json.loads(data)["services"]
        bindings = [(name, port.get("host_ip"), port["target"])
                    for name, service in services.items() for port in service.get("ports", [])]
        self.assertEqual(bindings, [("api", "127.0.0.1", 80)])
        self.assertNotIn("MYSQL_ROOT_PASSWORD", services["api"]["environment"])
        for name in ("db", "redis"):
            self.assertRegex(services[name]["image"], r"@sha256:[a-f0-9]{64}$")
