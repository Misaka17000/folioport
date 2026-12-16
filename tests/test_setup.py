import json
import os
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

    def test_private_lan(self):
        env = dict(os.environ, FP_LAN_IP="192.168.50.10", FP_CLIENT_CIDR="192.168.50.0/24", FP_PORT="18881")
        data = subprocess.check_output([
            "docker", "compose", "-f", "compose.yaml", "-f", "compose.loopback.yaml",
            "-f", "compose.lan.yaml", "config", "--format", "json",
        ], text=True, env=env)
        config = json.loads(data)
        self.assertFalse(config.get("networks"))
        services = config["services"]
        validate_shared_loopback(services)
        self.assertEqual(services["api"]["environment"]["FP_BASE_URL"], "http://192.168.50.10:18881/")
        services["api"]["environment"]["FP_CLIENT_CIDR"] = "0.0.0.0/0"
        with self.assertRaises(ValueError):
            validate_shared_loopback(services)
        services["api"]["environment"]["FP_CLIENT_CIDR"] = "192.168.50.0/24"
        services["api"]["ports"][0]["host_ip"] = "0.0.0.0"
        with self.assertRaises(ValueError):
            validate_shared_loopback(services)

    def test_published_ports(self):
        data = subprocess.check_output(
            ["docker", "compose", "config", "--format", "json"], text=True)
        services = json.loads(data)["services"]
        bindings = [(name, port.get("host_ip"), port["target"])
                    for name, service in services.items() for port in service.get("ports", [])]
        expected = services["api"]["environment"].get("FP_LAN_IP", "127.0.0.1")
        self.assertEqual(bindings, [("api", expected, 80)])
        self.assertNotIn("MYSQL_ROOT_PASSWORD", services["api"]["environment"])
        for name in ("db", "redis"):
            self.assertRegex(services[name]["image"], r"@sha256:[a-f0-9]{64}$")
