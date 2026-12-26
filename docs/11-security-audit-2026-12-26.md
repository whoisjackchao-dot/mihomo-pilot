# 2026-12-26 安全审计（凭据 / 订阅信息 / 依赖漏洞）

审计对象：`mihomo-pilot` 仓库 `main` @ `d9a63dd` + 本次改动前的工作区（69 个跟踪文件）。
方法：`tools/secret_scan.py`（工作区 + 全部 Git 历史 + 已知泄露值比对）、针对 URL / 关键词的补充
检索、`pip-audit`（依赖解析结果 + 容器内实际安装版本的 freeze）、`bandit` 静态分析、对
`web.py` / `panel.py` / `controller.py` / `prober.py` / `config.py` / `Dockerfile` /
`docker-compose.yml` / CI 的手工审读。审计时的工具版本：pip-audit 2.10.1、bandit 1.9.4。

## 结论摘要

| 检查项 | 结果 |
| --- | --- |
| 明文密码 / API key / Token（工作区 + 全历史） | **0 命中**（`secret_scan` exit 0） |
| 机场订阅 URL、节点服务器地址/端口、UUID、订阅凭据 | **0 命中**（补充 URL/关键词检索） |
| 订阅派生的**节点显示名**（含地区/线路代号） | 有：15 个文件、48 行 → **本次已脱敏**（§1.3） |
| RFC1918 内网地址（`192.168.31.138` 等） | 有，非机密（§1.2） |
| 依赖已知漏洞 | 修复前 **12 条 / 1 个包 / 6 个公告**（starlette 0.48.0）→ 升级后 `pip-audit` **0** |
| 静态分析 | bandit 18 条：High 0 / Medium 6 / Low 12，逐条研判无误报外的可利用项（§3） |
| 手工审读 | 无写接口、无 shell、HTML 已转义、无 `eval`；发现 2 个加固点已修、若干建议见 §5 |

一句话：**仓库里没有可用的密码、密钥或订阅凭据**；有一个真实的依赖漏洞面（starlette）已升级修复；
订阅侧残留的是「节点显示名」这类低敏感信息，已从当前代码/文档中换成通用占位名。

## 1. 凭据与订阅信息

### 1.1 扫描命令与结果

```powershell
# 工作区 + 全部历史 + 已知泄露值（blocklist 不入库）比对
python tools/secret_scan.py --repo . --include-history
# exit 0；JSON：secret 0、private 192、placeholder 79，blocklist 命中 0
python tools/secret_scan.py --repo . --tracked-only     # CI 同款：secret 0
```

- `secret` 档 0 命中：无 `password: xxx`、`secret: xxx`、API key、`Authorization: Bearer xxx`、
  URL 中的凭据、UUID 形态 token 等。
- 补充检索（自写脚本，未入库）：筛出全部 `https?://` 字面量，只有 `127.0.0.1`、GitHub 仓库地址、
  google/gstatic、pypi 等；**没有** `vmess://` / `vless://` / `ss://` / `trojan://` 分享链接，
  没有订阅 URL、订阅 token、UUID、节点域名/IP/端口。
- 历史扫描覆盖 `git rev-list --all` 的每个提交（含 2026-12-05 强推后的新历史）。
  2026-12-05 曾泄露的两个凭据已轮换（见 `SECURITY.md`），blocklist 比对 0 命中。

### 1.2 `private` 192 条与 `placeholder` 79 条是什么

- `private`：全部是 RFC1918 内网地址（`192.168.31.138` / `192.168.31.1` 等），出现在部署步骤、
  验收记录、`config.g3.yaml`（未入库）、`tools/jitter_proxy.py` 的示例参数里。内网地址不是凭据，
  只是暴露了一点内网拓扑；如需隐藏，可换成 `192.0.2.10` 之类的文档地址。
- `placeholder`：`<CONTROLLER_SECRET>`、`<PROXY_PASSWORD>` 等占位符，是文档里刻意保留的模板。

### 1.3 发现并已脱敏：订阅派生的节点显示名

`secret_scan` 只按「像不像凭据」判断，扫不出「机场给节点起的名字」。人工复查发现：
`README.md`、`docs/03/05/06/07/09/10`、`docs/ADR-002..005`、`src/mihomo_pilot/discover.py`
的 docstring、`tests/test_candidates.py`、`tests/test_discover.py` 里，约 48 行引用了真实订阅里的
节点显示名（含地区、线路代号、日期后缀，例如 `🇭🇰 Basic-香港-…|v202611` 这一类），共 34 个
不同名字；`🔰国外流量` 这个出口组名出现 23 次。它们**不是**连接凭据，但属于「订阅里来的信息」，
分享出去足以让人认出用的是哪家机场。

处理（本次）：

- 按最长匹配把 34 个节点名全部换成通用占位名：`🇭🇰 香港节点-A` / `🇺🇸 美国节点-A` /
  `香港节点-B` … （地区底色保留，这样 `test_region_key_uses_flag_prefix` 仍成立）；
- 出口组名 `🔰国外流量` → `🔰代理出口`（测试夹具与文档一起改，保持前后一致）；
- `tests/test_candidates.py` 的「首段回退」用例改为 `Node-香港-1` → `Node`；
- 改后全仓库 grep `Basic-|BGP|SSR-|家庭宽带|\|v2026|🔰国外流量` **无命中**；
  重新跑测试 **67 passed**（依赖升级版，见 §2）。

未处理、需知情的一点：**历史提交里仍有这些旧名字**（Git 历史不可变，仓库又已经公开）。
它们不是机密，风险低；若一定要清除，需要对全历史做 `git filter-repo` 重写并强推（会改变所有
提交哈希）。本次没有做，留给维护者决定。

分享包（§6）里不放 `.git`、不放 `config.yaml`，因此压缩包里完全没有这些旧名字。

## 2. 依赖漏洞：12 条 → 0

### 2.1 修复前

`requirements.txt` 的区间把 fastapi 锁在 `>=0.115,<0.120`，它会要求 `starlette<0.49`，于是
实际安装的是 **starlette 0.48.0**。`pip-audit -r requirements.txt` 报
`Found 12 known vulnerabilities in 1 package`（exit 1）：

| 公告（PYSEC / CVE / GHSA） | 问题 | 修复版本 |
| --- | --- | --- |
| PYSEC-2026-1942 / CVE-2025-62727 / GHSA-7f5h-v6xp-fcq8 | `FileResponse` 解析 Range 头为 O(n²)，可被未认证请求打满 CPU | 0.49.1 |
| PYSEC-2026-161 / CVE-2026-48710 / GHSA-86qp-5c8j-p5mr | Host 头校验缺失（BadHost）：`request.url` 路径可被污染 | 1.0.1 |
| PYSEC-2026-2281 / CVE-2026-48818 / GHSA-wqp7-x3pw-xc5r | Windows 上 `StaticFiles` 的 UNC 路径 SSRF | 1.1.0 |
| PYSEC-2026-2280 / CVE-2026-48817 / GHSA-x746-7m8f-x49c | `HTTPEndpoint` 按方法名 `getattr` 派发 | 1.1.0 |
| PYSEC-2026-249 / CVE-2026-54283 / GHSA-82w8-qh3p-5jfq | `request.form()` 的 `max_fields` 对 urlencoded 不生效 | 1.3.1 |
| PYSEC-2026-248 / CVE-2026-54282 / GHSA-jp82-jpqv-5vv3 | 请求路径未校验，`request.url` 拼接越界 | 1.3.0 |

（12 = 每个公告在多个版本区间里各出现一次/重复计数。）

**在本应用里的实际可利用性**：本项目只注册 4 个 GET 路由（`/healthz`、`/api/status`、`/metrics`、`/`），
不用 `FileResponse`、`StaticFiles`、`HTTPEndpoint`，不读 `request.form()`，不拿 `request.url` 做
路由或鉴权，容器是 Linux。也就是说这 6 个公告在本应用里**没有找到直接利用路径**；但
依赖面是真实存在的——只要将来加了静态文件或表单接口就会被波及。因此按「必须修」处理。

### 2.2 修复

```diff
-fastapi>=0.115,<0.120
+fastapi>=0.168,<0.170
+starlette>=1.6.0,<2.0
```

- `fastapi 0.168.5` 要求 `starlette>=1.6.0` 且 `pydantic>=2.9.0`（要求 Python≥3.11，镜像 3.12 满足）。
- 其余依赖不动：uvicorn 0.39.0、httpx 0.28.1、PyYAML 6.0.5、pydantic 2.14.4（均无已知漏洞）。
- 解析后新装：**fastapi 0.168.5、starlette 1.11.2**；多出两个传递依赖 `annotated_doc 0.0.7`、
  `opentelemetry_api 1.46.2`（纯 Python）。pydantic_core 等二进制轮子版本未变，Alpine/musl 可用。

### 2.3 验证

| 检查 | 修复前 | 修复后 |
| --- | --- | --- |
| `pip-audit -r requirements.txt` | 12 vulnerabilities / 1 package（exit 1） | **No known vulnerabilities found**（exit 0） |
| 对安装后 `pip list --format=freeze` 的精确版本再 audit | — | No known vulnerabilities found |
| `pytest -q`（用新版本安装的 `fastapi/starlette` 跑） | 67 passed | **67 passed**（1 warning：Starlette 提示 TestClient 与 httpx 的弃用，不影响功能） |
| `.138` 容器（重建后 `pip list` 实测 fastapi 0.168.5 / starlette 1.11.2） | — | 见 `07-evidence-log.md` E39（部署后补记） |

CI 新增 `audit` job：每次 push / PR 都跑 `pip-audit -r requirements.txt`，以后升级依赖再引入已知
漏洞会直接红灯。

## 3. bandit 静态分析（18 条，全部已研判）

`bandit -r src tools -q`：High 0、Medium 6、Low 12（共扫描 2222 行代码）。

| 规则 | 数量 / 位置 | 研判 |
| --- | --- | --- |
| B104 hardcoded_bind_all_interfaces | 1：`config.py:70` 默认 `host="0.0.0.0"` | **真实，但属既定设计**：面板就是给内网用的（Q07 未批准加鉴权）。见 §5 第 1 条。 |
| B310 urllib urlopen | 5：`tools/collect_cycles.py:29`、`fake_controller.py:44`、`probe_pypi.py:3,15`、`ttfb.py:17` | 误报：URL 都是操作者命令行给的常量，不是不可信输入；工具不随容器运行。 |
| B404/B603/B607 subprocess | 5：`tools/secret_scan.py:29,82,201` | 无 shell、参数固定为 `git`，误报（扫描器要调 git）。 |
| B311 random | 2：`tools/jitter_proxy.py:59`、`jitter_replay.py:63` | 误报：故障注入用随机延迟，不是密码学用途。 |
| B107 hardcoded_password_default | 4：`controller.py:30`、`prober.py:21,36`、`jitter_proxy.py:106` | 误报：默认值是空字符串 `""`。 |
| B101 assert | 1：`policy.py:45` | 误报：是内部不变量，不用于鉴权。 |

未加 `# nosec` 掩盖，保持扫描器原样输出即可复现。

## 4. 手工审读（按文件）

| 位置 | 结论 |
| --- | --- |
| `web.py:26-39` | 只有 4 个 GET 路由，没有任何写接口；`docs_url/redoc_url/openapi_url=None` 关掉了文档面。 |
| `panel.py` | 单文件内联 HTML/JS；所有动态字段过 `esc()` 后才拼进 `innerHTML`，数值用 `Number()`；无 `eval`。 |
| `controller.py:30-37,60,82,96` | controller 用 `Authorization: Bearer <secret>`；节点/组名直接拼进 URL 路径，**未做 URL encode**（见 §5 第 3 条）。 |
| `prober.py:21-33` | 代理口令 `quote()` 后嵌进 proxy URL；`trust_env=False`、`follow_redirects=False`。 |
| `config.py:70` | `server.host` 默认 `0.0.0.0`（见 §5 第 1 条）；`probe.url` 文档要求 HTTPS，代码不校验 scheme（§5 第 4 条）。 |
| `Dockerfile` | 基础镜像 `python:3.12-alpine`，非 root 用户 `pilot`（uid 10001）运行，有 HEALTHCHECK。 |
| `docker-compose.yml` | **本次加固**：`cap_drop: [ALL]`、`security_opt: [no-new-privileges:true]`（容器只需读配置 + 连接本机端口）。 |
| `.github/workflows/ci.yml` | **本次加固**：顶层 `permissions: contents: read`；`actions/checkout` / `actions/setup-python` 固定到 commit SHA（tag 可被上游重指）；新增 `audit` job。 |
| 日志 | `__main__.py:51` basicConfig INFO；httpx 日志只打请求 URL（不含 Authorization 头），不泄露 secret。 |

## 5. 本次未修 / 只能由使用者决定的问题

1. **面板与 API 无鉴权，且监听 `0.0.0.0:8787`（中）**。当前是「内网只读」的设计（`docs/01-decisions.md`
   的 `Q07` 仍待用户批准）。若路由器有任何 WAN 端口转发/ IPv6 暴露，或内网不完全可信，请至少：
   `server.host: 127.0.0.1`（只在本机看），或用防火墙只放行 LAN 网段到 `8787`，或等 Q07 的
   Basic Auth 实现。**这是部署环境的风险，不是仓库里的秘密。**
2. **路由器 SSH 仍是 `root/root`（高，在仓库之外）**。强烈建议改强口令 + 仅密钥登录。本次没有动它。
3. **controller 路径拼接未 URL encode（低）**：`/proxies/{node}/delay`、`PUT /proxies/{group}` 的
   name 若含 `/`、`?`、`#` 会打到别的路径。名字来自 mihomo 自己的 `/proxies`，订阅方能否恶意命名
   取决于机场；影响最多是该轮测量失败。建议下一版用 `urllib.parse.quote(name, safe="")`。
4. **`probe.url` / `controller.url` 的 scheme 未校验（低）**：`probe.url` 写成 `http://` 会退化成明文
   探测（测不到 TLS 握手）；`controller.url` 写成 `http://` 时 secret 以明文发在 LAN 上。二者都由
   本地配置文件决定，默认值都是 `https://` / `http://127.0.0.1`。建议文档保持「只填自己信任的地址」。
5. **`/root/mihomo-pilot/config.yaml` 权限 0644（低）**：文件里有 controller secret 与代理口令。
   容器以 uid 10001 读 root 拥有的 bind mount，不能简单改成 600（会读不到）；彻底做法是用 Docker
   secret / 只读挂载一个 `root:<gid>` + 640 的专用文件。本次未改动，路由器本身仅内网可达。
6. **历史提交中的节点显示名**（§1.3，低）：要清只能用 `git filter-repo` 重写并强推；没做。
7. **GitHub 不可达旧对象**（2026-12-05 事件，低）：旧凭据早已轮换，见 `SECURITY.md`。

## 6. 分享包

本次另出 `mihomo-pilot-0.1.0-share-20261226.zip`（在仓库外的 `D:\DSH\` 下生成并附 `SHA256SUMS`）：

- 只含**当前提交**的跟踪文件 + `USAGE.md`（使用说明）+ 本报告；
- 不含 `.git`（所以没有历史里的旧节点名/旧凭据痕迹）、不含 `config.yaml` / `config.g3.yaml`
  / `.secret-blocklist` / `.pydeps` / `evidence` / `deploy` 等本地文件；
- 代码里的节点名已是脱敏后的占位名；`config.example.yaml` 的凭据是空串或 `<...>` 占位符。

## 7. 复现命令

```powershell
# 凭据 / 隐私（需在干净克隆或当前仓库）
python tools/secret_scan.py --repo . --include-history
python tools/secret_scan.py --repo . --tracked-only

# 依赖缺口（需 pip install pip-audit bandit）
pip-audit -r requirements.txt --progress-spinner off
bandit -r src tools -q -f json -o bandit.json

# 升级后的功能回归
python -m pip install -r requirements.txt
python -m pytest -q

# 容器内实际版本 / 漏洞（在路由器上）
docker exec mihomo-pilot sh -c "pip list 2>/dev/null | grep -Ei 'fastapi|starlette'"
```
