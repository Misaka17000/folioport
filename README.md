# FolioPort

A local development server for personal research libraries. FolioPort runs a pinned
upstream data server and exercises the Zotero Web API v3 against real MySQL and Redis
containers. It has an independent deployment, account bootstrap and test suite.

[中文说明](README.zh-CN.md) · [架构与实施计划](docs/architecture.md) · [迁移与回滚](docs/migration.md) · [Security](SECURITY.md)

**Early development. Use disposable libraries only.** Personal libraries support
browser login, items, PDF and snapshot transfers, full text, notes and annotations.
See the [client test report](docs/client-checks.md) for tested combinations and limitations.
Do not connect a working library or reuse a live database volume.

## Before starting Docker services

Run `make check` on the Linux Docker host. This initializes local settings and
checks the rendered configuration and local IPv4 routes without creating bridges
or starting containers. The ingress and internal networks use explicit defaults
of `192.168.253.0/28` and `192.168.253.16/28`. To override them, set
`FP_INGRESS_SUBNET` and `FP_BACKEND_SUBNET` in `.env` to two disjoint, unused
/28 networks within 192.168.0.0/16 or 10.0.0.0/8.

Check your campus, office and VPN address plans as well. Remote subnets reached via
the default gateway may be invisible to a local route check. Use the Make targets
on the Docker host itself. Direct Compose startup bypasses the route check.

### Reuse the existing Docker bridge

On a trusted Linux host that should avoid creating new bridges, run `make init`
and add this line to the generated `.env` before `make check`.

```dotenv
COMPOSE_FILE=compose.yaml:compose.loopback.yaml
```

The three services then share a network namespace on the existing default bridge.
MySQL and Redis listen on loopback in that namespace. Only the API is published
on the host loopback. Other containers using the default bridge may reach the API.
Use a recent Compose version supporting `!reset`. Run `make down` before switching
modes and keep the same secrets and volume.

### Optional private LAN binding

To publish one API port on a private IPv4 interface, use a recent Docker Compose
with `!override`. Run `make init`, replace the relevant lines in `.env`, then
run `make check` and `make up` on the Docker host. The following example assumes a trusted LAN.

```dotenv
COMPOSE_FILE=compose.yaml:compose.loopback.yaml:compose.lan.yaml
FP_LAN_IP=192.168.50.10
FP_CLIENT_CIDR=192.168.50.0/24
FP_PORT=18791
```

The configured IP must belong to the host. Apache restricts remote clients to
the selected subnet. MySQL and Redis stay private. Configure clients to use
`http://192.168.50.10:18791/` in this example. HTTP exposes credentials to
network observers. Use an encrypted tunnel or TLS for untrusted networks.
Run integration tests only on a separate loopback deployment.

## Try it locally

On Linux with iproute2, Docker Engine, Docker Compose v2 or later, Git, GNU Make and Python 3.10+,
run the following from the root of a fresh clone. The initial build needs internet access.

```sh
make test
curl -fsS http://127.0.0.1:18791/itemTypes
```

The only published socket is the loopback API. Change `FP_PORT` in the generated
`.env` if necessary and rerun `make up`. Keep that file with the database, outside Git.
The API builds its own links from the same port setting.

| Command | Effect |
| --- | --- |
| `make init` | Create private random secrets once. Keep an existing environment untouched. |
| `make up` | Check configuration, fetch pinned sources, build and wait for healthy services. |
| `make smoke` | Create throwaway accounts and data, then exercise the running API. |
| `make test` | Run setup checks, start the stack and run the API tests. |
| `make upstream` | Compare the locked data server and schema to upstream, with no deployment changes. |
| `make logs` | Show recent local logs. Redact private data before sharing. |
| `make down` | Remove the containers and keep the MySQL volume. |

To create your own **test** account, run the following in a trusted terminal.

```sh
docker compose exec -T api php /opt/folioport/account.php reader
```

The output includes a personal API key. Store it privately and send it only as a
`Zotero-API-Key` header to this local instance. The command creates a new user and
rejects duplicate names. No public registration or default administrator is provided.

## Attachments, full text and notes

The stack still runs three containers. File bytes live in the private `objects` volume.
The API grants short-lived transfers and verifies the size and MD5 before registration.
The limits are 2 GiB per transfer and 100 GiB of registered attachments per
personal account by default. Replacing a file counts only the change in size.
Multipart overhead is separate. Leave additional storage for temporary copies.
On a disposable loopback stack with at least 6 GiB free, run
`FP_TEST_2GIB=1 python3 tests/large_transfer.py` to exercise a real 2 GiB
round trip and simulate near-quota writes. The test creates persistent test data.
Full text extracted by clients is compressed in the shard database. Personal-library
search scans stored text in small batches, with up to 300 matching keys per term.
This build has no server-side OCR or external search engine.

New volumes initialize automatically. For an existing **FolioPort development** volume,
back it up and run `make up` followed by `make migrate-storage` once before syncing.
The migration adds a table for full text. It does not import an older deployment's
buckets. Back up both MySQL and the objects volume at the same write boundary.
Deleting items does not reclaim unreferenced file bytes automatically.

## Local browser sign-in

For an existing local account, choose a separate password of at least 15 characters
from a private terminal on the Docker host. The helper prompts without passing
passwords as arguments. For an older FolioPort development volume, run
`make migrate-login` once after `make up` first. Fresh volumes include this table.

```sh
python3 tools/password.py reader
```

Clients that support a custom endpoint can create a login session using
`POST /keys/sessions`, open its local login URL, and poll
`GET /keys/sessions/{token}` for an independent device key. Both the browser and
client need access to the same loopback URL. Use a new test profile. If the
Docker host is remote, forward the same loopback port over a trusted tunnel.
Approve only requests you personally initiated. The session token can retrieve
the key until expiry, so do not share the login URL. Changing a password leaves
existing device keys valid. Revoke each unwanted key separately.

The browser flow handles new device grants only. Public enrollment, email recovery,
editing an existing key through the browser and linking a hosted account are outside
this build. The HTTP contract is tested separately from running real desktop clients.

## Manage device keys

The local operator can issue a separate key for each device. Use `write` for sync
clients and `read` for read-only tools. Both modes cover the personal library,
including note access. Neither grants access to groups.

```sh
docker compose exec -T api php /opt/folioport/account.php reader issue Phone write
docker compose exec -T api php /opt/folioport/account.php reader issue Viewer read
docker compose exec -T api php /opt/folioport/account.php reader list
```

The list shows numeric key IDs, labels, creation times and access modes. It omits
the key values. To disconnect a device, find its ID in the list. Replace
`KEY_ID` below with that number. Revocation is permanent, and the device
will need a new key to reconnect. It does not delete data already on the device.

```sh
docker compose exec -T api php /opt/folioport/account.php reader revoke KEY_ID
```

## What is tested

- Version negotiation, plain and compressed schema, key identity and access checks
- Collection membership, Unicode item creation, incremental changes and self links
- Cross-user isolation, stale write rejection and deletion records
- Read-only keys, device-specific revocation and access from a second device
- Both multipart formats, renamed files, archive transfer, wrong-digest rejection and byte ranges
- Rich notes, text updates, full-text retrieval and search, highlights, underlines, ink and comments

The tests leave synthetic data in the development volume. Use a separate Compose
project name, port and pair of subnets for a concurrent test run. HTTP support here intentionally covers
only a subset of the upstream API. A passing test does not establish compatibility
with a complete desktop or mobile sync.

## Design and licensing

See [upstream.lock.json](upstream.lock.json), [source provenance](NOTICE.md) and
[the AGPLv3 license](LICENSE). The deployment downloads upstream code at build time.
It does not require a third-party deployment repository. FolioPort is an independent
project. Zotero is a registered trademark of the Corporation for Digital Scholarship.
That organization does not sponsor or endorse FolioPort.
