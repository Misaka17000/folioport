# FolioPort

一套面向个人和小型研究团队的本地文献同步服务。项目直接使用官方开源数据引擎，独立维护容器、账号、存储适配、升级和恢复。当前版本供开发和联调使用。

[English](README.md) · [完整设计与里程碑](docs/architecture.md) · [从旧部署迁移](docs/migration.md) · [安全说明](SECURITY.md)

**只用空库和测试账号。** 已实现个人库、浏览器授权、PDF、网页快照、全文、笔记与批注的同步。生产库迁移和异机恢复尚未验收。不要挂载正在使用的数据库或把主力客户端指向这里。

## 启动前检查网络

**不新建网桥的方式**。在可信的 Linux Docker 主机执行 `make init`，然后在生成的 `.env` 中加入以下一行，再运行 `make check`。这也是校园网或 VPN 环境下避免自动分配网段的方式。

```dotenv
COMPOSE_FILE=compose.yaml:compose.loopback.yaml
```

这三个服务共用独立的网络命名空间，复用 Docker 已有的默认网桥。MySQL 和 Redis 仅监听该命名空间的回环地址。只有 API 映射到宿主机的 127.0.0.1。默认网桥上的其他容器可能直接访问 API，仅在可信主机使用。需要支持 `!reset` 的新版 Compose。切换模式前执行 `make down`，保留现有数据卷和密钥。

**默认方式**。两个 Docker 网桥使用显式的小子网。默认入口为 `192.168.253.0/28`，内部网络为 `192.168.253.16/28`。先在运行 Docker 的 Linux 主机上执行 `make check`，它只初始化本项目的配置并检查路由与配置，不创建网络或启动容器。

`make up` 和 `make test` 会先检查宿主机的 IPv4 路由。若有冲突，可在 `.env` 中设置 `FP_INGRESS_SUBNET` 和 `FP_BACKEND_SUBNET`，选择两个未使用、互不重叠的 /28 子网，范围限于 `192.168.0.0/16` 或 `10.0.0.0/8`。同机运行第二个项目时，端口和两个网段都要分开。不要直接用 `docker compose up` 跳过检查。

经默认网关访问的远端网络可能没有单独的路由记录。启动前还要对照校园网、办公网和 VPN 的地址规划，避开这些网段。远程 Docker 上下文无法用本地路由表验证。

## 可选的局域网部署

单机部署需要供其他设备访问时，使用支持 `!override` 的新版 Docker Compose。先运行 `make init`，在 `.env` 中设置下列参数，再运行 `make check` 和 `make up`。示例假设地址属于可信局域网。

```dotenv
COMPOSE_FILE=compose.yaml:compose.loopback.yaml:compose.lan.yaml
FP_LAN_IP=192.168.50.10
FP_CLIENT_CIDR=192.168.50.0/24
FP_PORT=18791
```

请换成实际的网卡地址和允许访问的客户端网段。此模式复用已有网桥，只发布指定 IPv4 地址上的 API 端口，MySQL、Redis 保持内部访问。示例中客户端填写 `http://192.168.50.10:18791/`。HTTP 不加密密码、设备密钥和资料，不可信网络应使用加密隧道或 TLS。请在独立的回环测试实例运行集成测试。

## 本机启动

需要 Linux、iproute2、Docker Engine、Docker Compose v2 或更新版本、Git、GNU Make 和 Python 3.10+。首次构建需要联网。进入仓库根目录运行以下命令。

```sh
make test
curl -fsS http://127.0.0.1:18791/itemTypes
```

首次运行会生成权限为 0600 的 `.env`，下载锁定的源码并建立独立的 MySQL 数据卷。默认只在本机开放一个 API 端口。若端口被占用，修改 `.env` 中的 `FP_PORT` 再执行 `make up`。服务对外生成的链接也使用这个端口。

| 任务 | 命令 |
| --- | --- |
| 初始化并启动 | `make up` |
| 验证配置 | `make check` |
| 查看官方代码和条目格式是否更新 | `make upstream` |
| 运行真实 API 测试，会在当前项目中写入测试账号与文献 | `make smoke` |
| 查看最近的容器日志 | `make logs` |
| 停止服务并保留数据卷 | `make down` |

要手工调试，可在可信终端创建一个新账号。命令会显示用户 ID 和个人密钥，重名会被拒绝。不要把输出粘贴到 Issue、截图或命令历史中。请求通过 `Zotero-API-Key` 请求头携带密钥。

```sh
docker compose exec -T api php /opt/folioport/account.php reader
```

## 附件、全文和笔记

仍然只需 API、MySQL、Redis 三个容器。附件按账号分目录写入 `objects` 卷。每次上传先授权，再校验大小和 MD5，登记后才与文献关联。单文件上限 2 GiB，个人库已登记的附件默认配额为 100 GiB。替换文件按新旧文件的大小差额计算用量，需为上传临时文件留出额外磁盘空间。下载用短期凭证，支持断点读取。

全文由客户端提取并上传，压缩后随分片数据库保存。服务端按资料库分批检索正文，每个检索词最多返回 300 个附件键。适合个人库，不含服务端 OCR。笔记通过进程内的 HTML 清理器处理，保留常用编辑器属性，过滤脚本、事件和未支持的样式。

新数据卷自动初始化。已有的 **FolioPort 开发库** 先备份，执行 `make up` 和一次 `make migrate-storage`，再开始同步。迁移只增加全文表，不会导入旧服务的附件。备份时应暂停写入并同时复制数据库和 `objects` 卷，删除条目后不会自动回收无引用文件。

若要验证容量边界，可在至少有 6 GiB 可用空间的临时回环部署中运行 `FP_TEST_2GIB=1 python3 tests/large_transfer.py`。测试会实际上传下载 2 GiB，并在独立临时账号中模拟接近总配额时的写入。测试数据会留在测试卷。

## 本地账号与浏览器授权

上面的命令创建账号和第一把个人密钥。若要启用浏览器登录，管理员可在服务器终端为现有账号设置独立密码。仅在提示时输入密码，至少 15 个字符。

```sh
python3 tools/password.py reader
```

新建的数据卷自动初始化密码表。早期 FolioPort 开发卷在 `make up` 后先执行一次 `make migrate-login`，再设置密码。此操作只用于本项目的测试库。

1. 在全新的测试配置中，让支持自建地址的客户端使用本机 API。远程开发时需将相同端口安全转发到客户端本机，浏览器也要能打开返回的回环地址。
2. 客户端创建登录会话并打开返回的页面。确认是自己刚发起的请求后，输入本地用户名和密码，授权该设备读写个人库。
3. 客户端轮询会话得到独立的设备密钥。浏览器不显示密钥。每次授权只完成一次，客户端可在上游的 15 分钟有效期内轮询结果。
4. 支持直接输入 API Key 的客户端也可继续用下方的设备密钥。更改密码不会撤销已有密钥，丢失设备时请单独撤销。

当前仅支持创建新会话，不支持通过网页修改已有密钥的权限。没有公开注册、邮件找回或官方账号关联。登录协议通过 HTTP 测试，仍需真机验证。

## 分别管理电脑与手机的密钥

每个设备单独签发密钥。同步客户端使用 `write`，只读工具使用 `read`。两者均限个人库，包含笔记权限，不授予群组权限。

```sh
docker compose exec -T api php /opt/folioport/account.php reader issue Phone write
docker compose exec -T api php /opt/folioport/account.php reader issue Viewer read
docker compose exec -T api php /opt/folioport/account.php reader list
```

列表只显示数字编号、设备名、创建时间和权限。丢失设备后，可将以下命令中的 `KEY_ID` 替换成对应编号。撤销后该密钥永久失效，其他设备仍可继续使用。已下载到设备的数据不会被远程清除。

```sh
docker compose exec -T api php /opt/folioport/account.php reader revoke KEY_ID
```

## 已经验证的功能

- API v3、Schema 版本和 gzip 响应，个人密钥识别。
- 创建文献、集合归属、中文标题、对象版本、增量读取和删除记录。
- 同一个人库的多把设备密钥、只读限制、跨账号撤销保护及单设备撤销。
- 跨账号访问被拒绝，旧版本写入返回 HTTP 412，已保存的修改仍在。

已在隔离的 Zotero 10 桌面配置和 Android 15 模拟器中验证双向同步。详见[客户端联调记录](docs/client-checks.md)和[验收表](docs/architecture.md)。

项目采用 [AGPLv3](LICENSE)，上游组件和商标说明见 [NOTICE](NOTICE.md)。本项目独立维护，未获官方背书。
