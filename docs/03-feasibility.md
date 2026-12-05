# mihomo-pilot：可行性核查与证据记录

> 日期：2026-12-05；版本：v0.1（阶段 0）
> **结论范围：文档／源码／本机与目标主机的隔离验证，不是端到端验收。**
> 本文所述"已可行"仅指"技术路径存在且已观察到证据"，不代表产品能力已具备。

## 1. 证据等级

| 标记 | 含义 |
| --- | --- |
| 实测 | 本次实际运行命令、调用接口或观察系统所得 |
| 类型或源码 | 读取了匹配版本的类型或固定提交的源码，但未运行对应功能 |
| 官方文档 | 厂商明确提供的接口或约束，**不等于**账户/设备已验证 |
| 拟定设计 | 本项目新规则，**不能标成现成功能** |
| 未验证 | 尚需账号、设备或实现验证，明确列为门槛 |

每条结论的格式：结论｜等级｜来源｜日期与版本｜验证范围。

## 2. 环境基线

| 项 | 值 |
| --- | --- |
| 目标主机 | iStoreOS 24.10.8，x86_64，`DISTRIB_REVISION=2026073111`，`x86/64` |
| CPU / 内存 | 4 核（`nproc` 缺失，按 `free -m` 与常见 N100 机型记录为 4 核待复核）；内存 3.86 GiB，无 swap |
| 磁盘 | `/overlay` 1.9G（可用 1.3G，32% 已用）；`/boot` 126M（可用 115M）；`/rom` 220M 满 |
| Docker | 客户端与服务端均 27.3.1；`/usr/bin/{docker,dockerd,containerd}` 存在；`/etc/init.d/dockerd` 可 `enable`+`start`；storage-driver `overlay2`；compose 插件 v2.39.1；`data_root=/overlay/upper/opt/docker` |
| mihomo | OpenClash 管理的 mihomo v1.19.33（`with_gvisor`，go1.26.10），PID 6779，watchdog 6792 |
| 配置 | `/etc/openclash/67_230_168_34.yaml`，82103 字节，单文件 |
| 控制器 | `external-controller: 0.0.0.0:9090`，`secret: <CONTROLLER_SECRET>`，`/version` 返回 `{"meta":true,"version":"v1.19.33"}` |
| 代理端口 | `mixed-port: 7893`、`port: 7890`、`socks-port: 7891`、`redir-port: 7892`、`tproxy-port: 7895`；`authentication: - Clash:<PROXY_PASSWORD>`（全局生效） |
| 客户端 | Windows，WLAN 2.4GHz 信道 3 速率 144Mbps；网关与 DNS 均指向 192.168.31.138 |
| 本地工具链 | Python 3.12.14；git 2.54.0；Node 24.16.0；**无 Go**；Docker Desktop 已安装但守护进程未运行 |

> **本基线不能证明**：4 核 CPU 型号（未读 `/proc/cpuinfo`）、长时间内存水位、`/overlay` 上镜像层实际占用增长速度、路由器重启后 `dockerd` 是否随开机自启（`enable` 只写入启动项，未做重启验证）。
> **基线不构成性能承诺。**

## 3. 隔离实验

| ID | 操作 | 观察 | 可得结论 |
| --- | --- | --- | --- |
| `E01` | `ls /usr/bin/docker*; /etc/init.d/dockerd enable; /etc/init.d/dockerd start; docker info` | 二进制齐全；启动后 `docker info` 输出 `Server Version: 27.3.1`、`Storage Driver: overlay2`、`Backing Filesystem: extfs` | 目标主机可运行容器。**不能**断言重启后自动拉起、不能断言长跑稳定 |
| `E02` | `curl -m6 -o /dev/null -w '%{http_code}' https://registry-1.docker.io/v2/`；`docker pull alpine:3.20` | 401（正常鉴权挑战）耗时 0.77s；拉取成功，镜像 7.81MB | 可从 Docker Hub 直连拉镜像。**不能**断言大镜像（>500MB）在 1.3G 可用空间下可行 |
| `E03` | `curl -H 'Authorization: Bearer <CONTROLLER_SECRET>' http://127.0.0.1:9090/version` | `{"meta":true,"version":"v1.19.33"}` | 控制器 REST 可达，Bearer secret 生效 |
| `E04` | 分别用 `127.0.0.1`、`[::1]`、`192.168.31.138` 加 `-U Clash:<PROXY_PASSWORD>` 经 7893 请求 gstatic | 三者均 `204`，耗时 0.58–0.65s；不带凭据返回 `407` | 容器可用 host 网络或 LAN IP + Basic 认证做**端到端**探测。**不能**断言容器 bridge 网络下 DNS/fake-ip 解析行为 |
| `E05` | `bench.py` 以 `CLASH_GROUP=Google` 对 5 个候选切组后实测 TLS 首字节 | 香港-家庭宽带-02 `181ms`；日本-BGP-01 `341ms`；香港-BGP-09 `394–830ms`；新加坡 `576–1015ms`；美国-BGP-05【优化】`810–899ms`；下载全部 ≈21Mbps | **API 延迟与真实体感可显著背离**（API 排序里 US-BGP-12 38ms 最低，实测却是 800ms 级），所以必须两段式判据。下载速率被客户端 2.4GHz 链路卡死，**不能**据此区分节点带宽 |
| `E06` | `GET /connections` 观察 `chains` | `www.google.com` → `Basic-美国-BGP-12 -> 自动选择 -> Google`；`wins.windows.com` → `DIRECT -> Microsoft` | 切换必须命中正确的组；只改 `手动选择` 对 Google 流量无效。出口 IP 探针（ip-api）走的是 `全球代理` 链路，不能用来验证 `Google` 组 |
| `E07` | `grep` 读取 yaml 的 `authentication` 与端口段 | yaml 由订阅生成、含 `authentication` 全局段、单文件 82KB；OpenClash 在订阅更新时会覆盖整份 yaml | **不得**以改 yaml 作为产品手段；只能用运行时 API。这是设计约束而非偏好 |

> 隔离实验是**历史特征证据**，不得冒充产品测试。`E05` 的数值来自 Windows 客户端跨 Wi-Fi 的链路，不能作为容器内部署后的性能基线。

## 4. 已知缺口与下一阶段证据要求

| ID | 缺口 | 需要的证据 | 当前处理 |
| --- | --- | --- | --- |
| `B01` | 容器内实测吞吐是否仍被链路限制 | 在 .138 上以 host 网络运行探针，直连 7893 下载 6MB×3，记录 Mbps | 现阶段不把吞吐作为判据；只承诺延迟类判据。**首要阻断门槛：吞吐判据** |
| `B02` | 订阅更新会重命名/增删节点 | 记录一次订阅更新前后的 `/proxies` 名称差集 | 候选按正则每周期重新解析，名称失效即跳过并记 `unknown_node`；不缓存节点名单为唯一来源 |
| `B03` | 路由器重启后 dockerd 与容器是否自启 | 重启一次并观察 `docker ps` 与 `/healthz` | 现阶段只声明"手工 `compose up` 可用"，**不声明**开机自愈 |
| `B04` | `/overlay` 仅 1.3G，镜像+构建缓存是否够用 | 记录构建前后 `df -h /overlay` 与 `docker system df` | 现阶段镜像上限 150MB、构建后清理缓存；超限则改为外部构建推送 |
| `B05` | bridge 网络下的 DNS / fake-ip 行为 | 以 bridge 启动容器并 `getent hosts google.com` | 现阶段统一 `network_mode: host`，不承诺 bridge 可用 |
| `B06` | 长时间运行的内存与切换稳定性 | 24h soak，每分钟采样 RSS 与切换次数 | 现阶段只声明短时可用；**不声明** 7×24 稳定 |
| `B07` | mihomo 无鉴权失败/限流行为 | 连续 200 次 `/proxies` 与 `PUT /proxies` 观察错误码 | 现阶段每周期调用次数设上限，失败即退避 |
| `B08` | 面板无鉴权即暴露在 LAN | 需要用户决定是否加访问控制 | 现阶段绑定 LAN 且只读，登记为 `Q07` |

> "需要的证据"必须写成可执行动作，不能写"进一步调研"。
> "当前处理"写口径限制，不写"待补充"。

## 5. 工作审视报告

**原定目标**：本阶段只做可行性核查与环境基线，钉死"哪些结论有证据"，不写产品代码、不部署。

**完成情况**：
- [x] 目标主机 Docker 能力、磁盘、内存、镜像拉取能力实测（`E01`、`E02`）
- [x] 控制器与代理端口可达性、鉴权方式实测（`E03`、`E04`）
- [x] 判据必要性实证：API 延迟与端到端体感背离（`E05`）
- [x] 组拓扑与流量走向实测（`E06`）
- [x] 设计约束确认：不改 yaml（`E07`）
- [ ] 吞吐判据是否可用（`B01`，需容器内部署后测）
- [ ] 重启自愈与 24h soak（`B03`、`B06`，未开始）

**发现的问题与修正**：

| 严重程度 | 具体问题 | 原因 | 本次修正 |
| --- | --- | --- | --- |
| 必须改正 | 最初把"API 延迟最低"当成"最快节点" | mihomo 的 `delay` 测的是节点到 gstatic 的握手，不含本地链路与真实目标差异 | 判据改为两段式：API 延迟初筛 + 经 7893 的端到端复测，并写入 `R03`/`G2` |
| 应当改正 | 曾用出口 IP 判断"切组是否生效" | 出口探针流量走 `全球代理` 链路，与目标组无关 | 改为读 `/connections` 的 `chains` 验证组命中（`E06`） |

**下次重点关注**：进入阶段 2 前需确认 `Q07`（面板访问控制）与 `Q08`（候选排除清单）；容器内吞吐（`B01`）在首个可演示增量里一并测。
