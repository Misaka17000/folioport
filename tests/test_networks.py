import unittest

from tools.check_networks import validate


def networks(front="192.168.253.0/28", back="192.168.253.16/28"):
    return {
        key: {"ipam": {"config": [{"subnet": value}]}}
        for key, value in (("ingress", front), ("default", back))
    }


class NetworkTest(unittest.TestCase):
    def test_no_implicit_allocation(self):
        for name in ("ingress", "default"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate({**networks(), name: {}}, [], {})

    def test_remote_networks_reached_by_default_gateway(self):
        for unsafe in ("172.16.0.0/16", "172.31.255.0/28", "10.0.0.0/8", "8.8.8.0/28"):
            with self.subTest(unsafe=unsafe), self.assertRaises(ValueError):
                validate(networks(unsafe), [{"dst": "default"}], {})

    def test_overlap(self):
        with self.assertRaises(ValueError):
            validate(networks(back="192.168.253.0/28"), [], {})
        for dst in ("192.168.253.0/24", "192.168.253.22", "192.168.253.0/28"):
            with self.subTest(dst=dst), self.assertRaises(ValueError):
                validate(networks(), [{"dst": dst, "dev": "vpn0"}], {})

    def test_repeated_start_accepts_only_own_routes(self):
        routes = [{"dst": dst, "dev": "br-owned"}
                  for dst in ("192.168.253.0/28", "192.168.253.1", "192.168.253.15")]
        validate(networks(), routes, {"ingress": "br-owned"})
        with self.assertRaises(ValueError):
            validate(networks(), routes, {"ingress": "br-other"})
