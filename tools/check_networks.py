"""Refuse implicit allocations and routes that would mask an existing network."""
from ipaddress import IPv4Network
import json
import subprocess


# Remote private networks reached via the default gateway may have no route
# entry of their own. Avoid Docker's entire common 172.16/12 allocation range.
POOLS = (IPv4Network("192.168.0.0/16"), IPv4Network("10.0.0.0/8"))


def validate(networks, routes, bridges):
    if set(networks) != {"ingress", "default"}:
        raise ValueError("Expected exactly the ingress and default networks")
    checked = []
    for name, network in networks.items():
        configs = network.get("ipam", {}).get("config", [])
        if len(configs) != 1 or not configs[0].get("subnet"):
            raise ValueError(f"{name} needs one explicit IPv4 subnet")
        subnet = IPv4Network(configs[0]["subnet"])
        if subnet.prefixlen != 28 or not any(subnet.subnet_of(pool) for pool in POOLS):
            raise ValueError(f"{name} must be a /28 in 192.168.0.0/16 or 10.0.0.0/8")
        if any(other.overlaps(subnet) for other in checked):
            raise ValueError("The two Compose networks overlap")
        for route in routes:
            destination = route.get("dst", "default")
            if destination in ("default", "0.0.0.0/0"):
                continue
            existing = IPv4Network(destination, strict=False)
            if not subnet.overlaps(existing):
                continue
            if name in bridges and route.get("dev") == bridges[name] and existing.subnet_of(subnet):
                continue  # This project's own bridge, including its local gateway.
            raise ValueError(f"{name} subnet {subnet} overlaps host route {existing}")
        checked.append(subnet)


def local_bridges(project):
    ids = subprocess.check_output([
        "docker", "network", "ls", "-q", "--filter",
        f"label=com.docker.compose.project={project}",
    ], text=True).split()
    if not ids:
        return {}
    networks = json.loads(subprocess.check_output(["docker", "network", "inspect", *ids]))
    return {
        net["Labels"]["com.docker.compose.network"]: "br-" + net["Id"][:12]
        for net in networks if net["Driver"] == "bridge"
    }


if __name__ == "__main__":
    config = json.loads(subprocess.check_output(["docker", "compose", "config", "--format", "json"]))
    try:
        routes = json.loads(subprocess.check_output(["ip", "-j", "-4", "route", "show", "table", "all"]))
        validate(config["networks"], routes, local_bridges(config["name"]))
    except FileNotFoundError:
        raise SystemExit("Install iproute2 to check network routes before startup")
    except ValueError as error:
        raise SystemExit(f"Network check failed. {error}. Check FP_INGRESS_SUBNET and FP_BACKEND_SUBNET.")
    print("Compose networks checked against local IPv4 routes")
