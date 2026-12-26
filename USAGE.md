# mihomo-pilot 使用说明

> 版本：v0.1.0（2026-12-26 安全审计后）· 许可证 MIT · 仓库 <https://github.com/whoisjackchao-dot/mihomo-pilot>
> 更详细的设计与验收记录在 `docs/`；本文件是给第一次用的人看的操作手册。

## 1. 它是什么

`mihomo-pilot` 是一个跑在**旁路路由器**（OpenWrt / iStoreOS，x86_64）Docker 容器里的
**节点自动择优**小服务。它对接 mihomo / Clash.Meta 的 `external-controller` API：

1. 定期（默认 60 秒）用 API 延迟对所有节点做一次**初筛**；
2. 对初筛出来的候选节点，**真真切切经代理端口量完整 TLS 首字节**（不是 ping，不是 API 延迟）；
3. 只有「连续 2 轮都是同一个节点最快，且比当前快 40ms 以上」才把配置里的代理组
   `PUT` 到那个节点；
4. 全程带冷却（默认 300s）、每小时切换上限（默认 6 次）、失败重试、还原失败提示。

它**不**改订阅、**不**改 yaml、**不**重启 mihomo；只有一个只读面板（默认 8787）。

它解决的问题：mihomo 自带的 `url-test` 用的是「节点自己报的 API 延迟」，这个数字和真实体验
经常反着来（实测里某美国节点 API 延迟 38ms 最低，真实 TLS 却是 800ms 级）。本服务量的是
第三种东西。

## 2. 前提条件

| 需要 | 说明 |
| --- | --- |
| 能跑 Docker 的 x86_64 Linux 路由器 | 实测环境：iStoreOS 24.10、3.86GB 内存、Docker + docker compose 插件 |
| 路由器上已有 mihomo（OpenClash） | 需要开启 `external-controller`（默认 `127.0.0.1:9090`）并知道 `secret` |
| 一个可用的代理端口 | 通常是 `mixed-port`（实测 `7893`）；如果配置了 `authentication:`，需要知道用户名/口令 |
| 一台开发机（可选） | 只用来 `git clone` / 跑测试；路由器上**不需要 Python** |

> 本项目本身**不提供代理功能**，也不监听代理端口：流量依旧走 mihomo，本项目只负责「选哪个节点」。

## 3. 五分钟上手

### 第 1 步：把代码放到路由器上

```bash
# 在路由器上（SSH）
mkdir -p /root/mihomo-pilot
cd /root/mihomo-pilot
# 把仓库里的文件传进来（scp / rsync / git clone 都行；需要 Dockerfile、docker-compose.yml、src/、requirements.txt）
cp config.example.yaml config.yaml
vi config.yaml
```

> 也可以直接在路由器上 `git clone`，但要注意别把包含密钥的 `config.yaml` 提交上去
> （`.gitignore` 已忽略 `config.yaml`）。

### 第 2 步：改 `config.yaml` 里必须填的几项

最小需要改的：

```yaml
controller:
  url: "http://127.0.0.1:9090"   # mihomo external-controller（本机）
  secret: "<你的 controller secret>"   # OpenClash yaml 里的 secret；401 就是它不对

proxy:
  url: "http://127.0.0.1:7893"   # mixed-port 或 http port
  username: "<用户名>"            # yaml 里有 authentication: 就要填
  password: "<口令>"              # 没有就都留空
```

托管哪些组，二选一：

- **显式白名单**（简单可控）：`groups: [Google, YouTube, 全球代理]`，`group_discovery: "off"`；
- **自动发现**（推荐订阅会改名的人）：`groups: []`，`group_discovery: "rule"`——每轮从 mihomo
  `/rules` 的走代理规则链里找「共同的出口 Selector」。**注意 `off`/`rule` 必须加引号**：
  YAML 1.1 会把裸 `off` 解析成布尔 `False`，程序会报配置错误（2016-12 踩过的坑）。

首次先 `dry_run: true`（示例默认值就是 true）。其余保持默认即可。

### 第 3 步：构建并启动

```bash
cd /root/mihomo-pilot
docker compose up -d --build        # 首次约 30–60 秒（拉基础镜像、装依赖、构建）
docker ps --format '{{.Names}} | {{.Status}}'   # 等到显示 Up ... (healthy)
docker compose logs -f              # Ctrl-C 退出查看
```

看到类似 `controller=... probe=...`、`round ...` 的日志就说明跑起来了。

### 第 4 步：看它「打算怎么做」（dry run）

```bash
curl -s http://127.0.0.1:8787/api/status | head -c 1500
```

关键字段：

| 字段 | 含义 |
| --- | --- |
| `status` | `ok` 正常；`controller_error` 控制器或组名有问题；`controller_down` 控制器连不上 |
| `dry_run` | `true` 时只记录「本会切到谁」，不真正改组 |
| `groups` | 本轮实际托管的组名（`rule` 模式下自动发现的也在这里） |
| `configured_groups` | 配置文件里显式写的组 |
| `group_discovery` | 当前是 `off` 还是 `rule` |
| `round.groups.<组名>` | 该组本轮：`now`（现在指向）、`current_e2e_ms`、`best`、`best_e2e_ms`、`decision.reason` |
| `round.groups._measurements` | 每个候选节点的 `api_delay_ms` / `e2e_ms` / 失败数 |
| `round.restore_errors` | 非空说明测量完没能把组还原回去（见第 7 节） |
| `history` | 最近的切换记录（时间、从哪到哪、改善多少、结果） |

确认 `status: ok`、组名正确、`decision` 的 `best` 看着合理以后，把 `config.yaml` 的
`dry_run` 改成 `false`，再：

```bash
docker compose up -d          # 重建容器让新配置生效（不是 restart，restart 不会重读配置文件）
```

### 第 5 步：面板

浏览器打开 `http://<路由器IP>:8787/`（实测 `http://192.168.31.138:8787/`）。
只读面板每 5 秒刷新，显示各组当前节点、延迟、最近决策与切换历史。
另有 `/api/status`（JSON）、`/metrics`（Prometheus 文本）、`/healthz`（存活）。

## 4. 配置项一览（`config.example.yaml`）

所有键都可省略，省略取默认值；**未知键会启动失败**（避免拼写错误静默生效）。

| 键 | 默认/示例 | 说明 |
| --- | --- | --- |
| `controller.url` | `http://127.0.0.1:9090` | mihomo external-controller 地址 |
| `controller.secret` | `""` | controller 的 `secret`（请求头 `Authorization: Bearer …`） |
| `controller.timeout_s` | `5` | 控制器请求超时（秒） |
| `proxy.url` | `http://127.0.0.1:7893` | 端到端探测走的代理端口（mixed-port / http port） |
| `proxy.username` / `proxy.password` | `""` | 代理端口的 Basic 认证；没有 `authentication:` 就留空 |
| `groups` | 示例是 `[Google, YouTube, 全球代理]` | 显式托管组白名单；只写这些组 |
| `group_discovery` | `"off"` | `"off"`：只用 `groups`；`"rule"`：每轮从 `/rules` 自动发现走代理规则链的共同出口 Selector，与 `groups` 取并集去重。**必须带引号** |
| `candidates.include` | `[]` | 正则白名单（空 = 全部节点） |
| `candidates.exclude` | `DIRECT/REJECT/PASS/COMPATIBLE/^Expire:/^Sync:/^Traffic:/官网` | 正则黑名单；机场的「订阅信息」假节点默认被排除 |
| `probe.url` | `https://www.google.com/generate_204` | 探测 URL，**必须 HTTPS**；建议设成你真正在用的站点 |
| `probe.samples` | `3` | 每个节点测几次（取中位数） |
| `probe.timeout_s` | `5` | 单次探测超时 |
| `probe.top_n` | `10` | API 初筛后进入端到端复测的总数上限 |
| `probe.per_region` | `2` | 每个地区最多保留几个候选（避免初筛被单一地区垄断） |
| `probe.max_concurrency` | `6` | 复测并发数 |
| `policy.margin_ms` | `40` | 端到端中位差值要超过它才考虑切换 |
| `policy.confirmations` | `2` | 连续几轮认定同一目标才切 |
| `policy.cooldown_s` | `300` | 同一组两次切换的最小间隔（秒） |
| `policy.max_switch_per_hour` | `6` | 每小时切换上限 |
| `server.host` / `server.port` | `0.0.0.0` / `8787` | 面板监听地址/端口（只想本机看就设 `127.0.0.1`） |
| `interval_s` | `60` | 每轮间隔（秒）；实测部署用 120 |
| `dry_run` | `true` | `true`：只报告不写组（测量期的临时钉住/还原仍会发生） |
| `log_level` | `INFO` | 日志级别 |

一个「生产可用」的最小例子（脱敏）：

```yaml
controller:
  url: "http://127.0.0.1:9090"
  secret: "<CONTROLLER_SECRET>"
proxy:
  url: "http://127.0.0.1:7893"
  username: "Clash"
  password: "<PROXY_PASSWORD>"
groups: []
group_discovery: "rule"
interval_s: 120
dry_run: false
```

命令行的临时覆盖：`python -m mihomo_pilot -c config.yaml --once`（只跑一轮打印 JSON 后退出）、
`--check`（只校验配置并连通控制器）、`--dry-run` / `--live`、`--host` / `--port` / `--log-level`。
环境变量 `MIHOMO_PILOT_CONFIG` 可指定配置文件路径（容器里就是 `/app/config.yaml`）。

## 5. 它是怎么选的（为什么不会乱切）

1. **API 延迟初筛**：`GET /proxies/{node}/delay`，快而便宜；按 `per_region` 给每个地区留名额；
2. **端到端复测**（ADR-004「钉住测量」）：把组临时 `PUT` 到候选节点 → 经代理端口对 `probe.url`
   做完整 TLS 请求，取首字节中位数 → 测完**还原**组原来的节点（最多重试 3 次）；
3. **判据**：候选比当前快 `margin_ms` 以上才进入「待确认」；连续 `confirmations` 轮都是它，
   且过了冷却、没超每小时上限，才真正写组。否则 `hold`（原因写在 `reason` / `reason_text`）。
4. `dry_run: true` 时 2、3 照做，只是最后一步记录为 `dry_run` 不写组。

注意：**测量期间**（每轮约 10–13% 的时间）新建连接可能落在候选节点上；已建立的连接不受切组影响。
介意的话把 `interval_s` 调大、`top_n`/`samples` 调小。

## 6. 日常运维

```bash
docker compose logs -f --tail 100             # 看日志
docker stats --no-stream mihomo-pilot         # 内存/CPU
curl -s http://127.0.0.1:8787/api/status | head -c 800
curl -s http://127.0.0.1:8787/metrics | head -20
curl -s http://127.0.0.1:8787/healthz         # 进程活着就 200，不代表 controller 正常！

# 升级（改了源码或依赖）：
cd /root/mihomo-pilot && docker compose up -d --build
```

- 判断「最近是否正常」看 `/api/status` 的 `status`，不要只看 `/healthz`。
- mihomo 重启 / 订阅更新后组会被重置回 yaml 默认值，本服务下一轮会再写好，这是设计预期。
- 容器重启后策略状态（冷却、切换计数）清零，最多导致一次多余切换。
- 路由器重启后容器会自动启动（`restart: unless-stopped`，实测通过）。

## 7. 常见问题

| 现象 | 原因 / 处理 |
| --- | --- |
| 日志有 `407 Proxy Authentication Required` | 代理端口有 `authentication:`，`proxy.username/password` 没填或不对 |
| 日志有 `401` / `Unauthorized` | `controller.secret` 不对（注意 OpenClash 重启会用 uci 覆盖 yaml 里的 secret） |
| `status: controller_down` | mihomo 的 external-controller 没开 / 地址不对 / 防火墙。`curl -H "Authorization: Bearer <secret>" http://127.0.0.1:9090/version` 验证 |
| `status: controller_error` 且日志说组不存在 | `groups` 里的组名不存在（订阅刷新后改名了）。改用 `group_discovery: "rule"` + `groups: []`，或把 `groups` 改成 `/proxies` 里真实存在的名字 |
| `groups` 是空的 | 显式写的组全被跳过了；或 `rule` 模式没发现共享出口。给 `groups` 加至少一个真实存在的组 |
| 一直没有切换 | `dry_run: true`？或改善没超过 `margin_ms`、没连续 `confirmations` 轮、还在冷却、或到了每小时上限。看 `decision.reason` |
| `round.restore_errors` 非空 / 面板顶部红色「还原失败」 | 测量结束把组还原回去失败（已重试 3 次）。组可能停在候选节点，下一轮会自动纠正；若持续，请查 controller 日志 |
| 8787 端口被占用 | 改 `server.port`，`docker compose up -d` 重建 |
| 启动报「未知键」 | `config.yaml` 里有拼写错误或多余缩进；对照 `config.example.yaml` |
| `group_discovery: off` 被解析成 False | 必须加引号：`"off"`（程序也接受布尔 False 并归一为 off，但推荐加引号） |
| 容器里看不到 Python | 正常：路由器不需要 Python，一切在容器内 |

## 8. 升级 / 回滚 / 卸载

```bash
# 升级（改了源码或依赖）：
cd /root/mihomo-pilot && docker compose up -d --build

# 回滚镜像：先 docker tag 旧镜像 mihomo-pilot:current，再改 compose 的 image 或 tag 后 up
#   docker tag mihomo-pilot:0.1.0 mihomo-pilot:rollback && 把 image 指回它再 up -d

# 卸载：
cd /root/mihomo-pilot && docker compose down --rmi local
rm -rf /root/mihomo-pilot        # 连配置和 soak.log 一起删（可选）
```

卸载/重装已演练过（见 `docs/10-delivery.md`）：`down --rmi local` → `up -d --build` → 约 39 秒内
恢复 healthy 并跑完第一轮。

长稳采样（可选，验证 24h 以上内存不涨）：`tools/soak.sh` 每 10 分钟往
`/root/mihomo-pilot/soak.log` 追加一行（健康状态、内存、`status=`）。在路由器 crontab 里加一行：
`*/10 * * * * /root/mihomo-pilot/tools/soak.sh`；从 Windows 解压覆盖 `tools/` 后记得
`chmod +x /root/mihomo-pilot/tools/soak.sh`。

## 9. 安全提示（务必读）

- `config.yaml` 含 controller secret 和代理口令：**不要提交到 Git、不要发群里**（`.gitignore` 已忽略）。
- 面板/API **没有鉴权**（只读）。请只在家庭内网使用；不要做 WAN 端口转发到 `8787`（以及 `9090`、`7893`）。
  想只在本机看，把 `server.host` 改成 `127.0.0.1`。
- 路由器 SSH 请尽快从默认的 `root/root` 改成强口令或密钥登录，并限制来源网段。
- 完整威胁模型、2026-12-05 凭据泄露事件与处置、2026-12-26 安全审计：见 `SECURITY.md` 与
  `docs/11-security-audit-2026-12-26.md`。
- 本项目发布物已做基础安全扫描：`tools/secret_scan.py`（凭据/隐私，CI 全历史跑）、
  `pip-audit`（依赖漏洞，CI 每次跑）。提交前可启用本地钩子：`git config core.hooksPath .githooks`。

## 10. 已知限制

- 只支持 mihomo / Clash.Meta 的 API（老 Clash Premium 没有 `/proxies/{name}/delay`）。
- 只按一个 `probe.url` 排序：单站点质量不等于全局质量，请设成你最在意的那个站点。
- 探测本身也占带宽（每轮每候选节点 `samples` 个小请求），别把 `samples` 调到 10 以上。
- 测量期临时钉住组（见 §5）；还原重试仍可能失败（面板会提示，下一轮自愈）。
- 抖动注入只模拟了单侧延迟尖刺（20 轮 0 误切），未模拟「节点突然变快」或丢包形态。
- 只有 IPv4 代理探测；不测 IPv6。
- 容器重启后策略状态清零。

## 11. 本压缩包里有什么

| 内容 | 说明 |
| --- | --- |
| `README.md` | 项目简介与设计摘要 |
| `USAGE.md` | 本文件（使用说明） |
| `docs/` | 需求、决策、可行性、证据、验收、安全审计（`11-security-audit-2026-12-26.md`） |
| `src/mihomo_pilot/`、`tests/` | 源码（Python 3.12）与 67 个测试 |
| `tools/` | 开发/验收工具（不随容器运行） |
| `config.example.yaml` | 配置示例（凭据为空或占位符） |
| `Dockerfile`、`docker-compose.yml`、`requirements.txt` | 构建与运行 |
| `SECURITY.md`、`THIRD-PARTY.md`、`LICENSE`、`PUBLISH.md` | 安全说明、第三方声明、MIT、发布流程 |
| `SHA256SUMS` | 包内每个文件的 SHA-256（校验解压是否完整） |

压缩包不含 `.git` 历史、`config.yaml`、`config.g3.yaml`、`.secret-blocklist`、`.pydeps`、
`evidence/` 等本地/敏感文件；仓库中出现过的真实节点显示名已换成通用占位名（见安全审计 §1.3）。

## 12. 开发与测试（可选）

```bash
python -m pip install -r requirements.txt
python -m pytest -q                      # 67 个测试，不需要真实 mihomo
python -m mihomo_pilot -c config.yaml --once
```

需要 Python 3.12+。测试用内存里的假控制器跑通 `/version`、`/proxies`、
`/proxies/{name}/delay`、`PUT /proxies/{group}` 的完整装配。

许可：MIT（见 `LICENSE`）。
