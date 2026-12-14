# FolioPort

一套面向个人和小型研究团队的本地文献同步服务。项目直接使用官方开源数据引擎，独立维护容器、账号、存储适配、升级和恢复。当前是供开发使用的第一阶段。

[English](README.md) · [完整设计与里程碑](docs/architecture.md) · [从旧部署迁移](docs/migration.md) · [安全说明](SECURITY.md)

**只用空库和测试账号。** 目前已验证个人库元数据读写，尚未提供 PDF 存储、笔记 HTML 清理、桌面登录和生产迁移。不要挂载正在使用的数据库或把主力客户端指向这里。

## 启动前检查网络

两个 Docker 网桥使用显式的小子网。默认入口为 `192.168.253.0/28`，内部网络为 `192.168.253.16/28`。先在运行 Docker 的 Linux 主机上执行 `make check`，它只初始化本项目的配置并检查路由与配置，不创建网络或启动容器。

`make up` 和 `make test` 会先检查宿主机的 IPv4 路由。若有冲突，可在 `.env` 中设置 `FP_INGRESS_SUBNET` 和 `FP_BACKEND_SUBNET`，选择两个未使用、互不重叠的 /28 子网，范围限于 `192.168.0.0/16` 或 `10.0.0.0/8`。同机运行第二个项目时，端口和两个网段都要分开。不要直接用 `docker compose up` 跳过检查。

经默认网关访问的远端网络可能没有单独的路由记录。启动前还要对照校园网、办公网和 VPN 的地址规划，避开这些网段。远程 Docker 上下文无法用本地路由表验证。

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

## 第一阶段验证了什么

- API v3、Schema 版本和 gzip 响应，个人密钥识别。
- 创建文献、集合归属、中文标题、对象版本、增量读取和删除记录。
- 同一个人库的多把设备密钥、只读限制、跨账号撤销保护及单设备撤销。
- 跨账号访问被拒绝，旧版本写入返回 HTTP 412，已保存的修改仍在。

尚未完成桌面端和 Android 端的端到端同步测试。具体支持范围以[验收表](docs/architecture.md)为准。

项目采用 [AGPLv3](LICENSE)，上游组件和商标说明见 [NOTICE](NOTICE.md)。本项目独立维护，未获官方背书。
