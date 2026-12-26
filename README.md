# mihomo-pilot

给 mihomo / Clash.Meta 做**节点自动择优**的旁路小服务：定期量真实端到端延迟，只在你白名单里的代理组上把流量切到更快的节点，并守住抖动、冷却、每小时次数上限。

跑在旁路路由（OpenWrt / iStoreOS）的 Docker 容器里，只依赖 mihomo 的 external-controller API 和 `mixed-port`，不修改订阅、不改 yaml。

> 仓库：<https://github.com/whoisjackchao-dot/mihomo-pilot>｜MIT｜v0.1.0
> 验收记录（含未通过的项）：[`docs/09-acceptance.md`](docs/09-acceptance.md)｜已知限制见文末。
> 新手使用说明：[`USAGE.md`](USAGE.md)｜安全审计：[`docs/11-security-audit-2026-12-26.md`](docs/11-security-audit-2026-12-26.md)。

## 为什么不是 url-test

mihomo 的 `url-test` 用**节点自己报的 API 延迟**排序，这个值和真实体验经常反着来。同一时段、同一台路由器上的实测（2026-12-05）：

| 量的是什么 | 香港节点 | 美国节点 | 谁赢 |
| --- | --- | --- | --- |
| `/proxies/{name}/delay`（API 延迟） | 41 ms | 38 ms | 美国 |
| `http://…/generate_204`（明文 1 RTT） | 105 ms | 420 ms | 香港 |
| `https://www.google.com/generate_204`（完整 TLS） | 180 ms | 826 ms | 香港 |

也就是说 url-test 会把你的 Google 流量切到"延迟数字最好看、实际慢 4 倍"的节点上。本项目测的是**第三种**。

实测效果（2026-12-05，3.86G 内存的 x86 旁路路由，OpenClash + 香港/美国节点）：

- `YouTube` / `全球代理` 两个组从 `🇺🇸 美国节点-A`（676.7 ms）自动切到 `🇭🇰 香港节点-A`（178.1 ms），改善 **498.6 ms（3.8×）**，切换记录含时间/来源/目标/判据/结果；
- 稳定后三组连续多轮保持在最优节点 ±1%，`Google` 组全程未误切；
- 控制器被人为阻断时，该轮 `controller_ok=false`、8.1 s 结束、**没有写任何组**，恢复后下一轮自动继续；
- 镜像 69 MB，常驻内存 40 MiB。
- 用故障注入代理让 `PUT /proxies` 失败：全部失败时该轮不写组、不记历史；"钉住成功但还原被拒"时组会停在候选节点，面板顶部出现红色"还原失败"横幅（还原最多重试 3 次）。

## 它做什么 / 不做什么

做：

- 每轮先按 API 延迟初筛，再对候选做真实 TLS 端到端复测（中位数，多采样）
- 只在配置的组（默认 `Google` / `YouTube` / `全球代理`）上写 `PUT /proxies/{group}`；订阅刷新把组名改掉后，可设 `group_discovery: rule` 从 `/rules` 自动发现共享出口组（`groups: []` 时只用自动发现）
- 切换需要连续 `confirmations` 轮认定同一目标，且改善超过 `margin_ms`
- 冷却时间、每小时切换上限、失败自动重试；控制器不可达时降级为"只报告不动作"
- 测量结束还原组时最多重试 3 次，失败写进 `round.restore_errors` 并在面板显示，不静默
- 只读面板 `/`、JSON `/api/status`、Prometheus `/metrics`、`/healthz`
- `dry_run: true` 时不切换策略目标，只把"本会切到哪"记成 `dry_run`；**测量阶段的临时钉住/还原仍会发生**（约每轮 10–13% 的时间，见 `docs/ADR-004-pin-measure.md`）

不做（有意）：

- 不改订阅文件、不改 yaml、不重启 mihomo
- 不做测速（不下载大文件），不测你的真实带宽
- 不提供任何写操作 HTTP 接口（面板只读，切换只由内部策略触发）
- 不代理客户端流量：它不监听代理端口，流量仍走 mihomo

## 快速开始（Docker，旁路路由上）

```bash
# 1. 在路由器上准备配置
mkdir -p /root/mihomo-pilot
cp config.example.yaml /root/mihomo-pilot/config.yaml
vi /root/mihomo-pilot/config.yaml       # 填 controller.secret、proxy.username/password、groups

# 2. 起容器（host 网络：直连 127.0.0.1:9090 与 127.0.0.1:7893）
docker compose up -d --build

# 3. 看它怎么判断（recommended: 先 dry_run: true 跑一轮）
docker compose logs -f
curl -s http://127.0.0.1:8787/api/status | head -c 800
```

`config.yaml` 含密钥，不要提交到仓库（`.gitignore` 已忽略）。

## 本机开发

```bash
python -m pip install -r requirements.txt
python -m pytest                 # 67 个测试，不需要真实 mihomo
python -m mihomo_pilot -c config.yaml --once    # 只跑一轮，便于调试
```

需要 Python 3.12+。测试里 `tests/test_engine_contract.py` 用内存里的假控制器跑通
`/version`、`/proxies`、`/proxies/{name}/delay`、`PUT /proxies/{group}` 的完整装配。

## 配置要点

| 键 | 说明 |
| --- | --- |
| `controller.url` / `secret` | mihomo external-controller，secret 对应 yaml 的 `secret:` |
| `proxy.url` / `username` / `password` | 端到端探测走的代理端口；yaml 有 `authentication:` 时必须填 |
| `groups` | 白名单，只写这些组；组不存在会被跳过并记错误。`group_discovery: rule` 时可为空 |
| `group_discovery` | `off`（默认，只用 `groups`）或 `rule`：每轮按 mihomo `/rules` 自动发现共享出口 Selector（所有走代理规则链的交点；无交点退回 `Match` 链最后一个 Selector），与 `groups` 取并集去重 |
| `probe.url` | 必须 HTTPS；建议就是你真的在用的站点（默认 google 204） |
| `probe.per_region` | 初筛按地区保底，否则会全被美国节点占满 |
| `policy.*` | `margin_ms` / `confirmations` / `cooldown_s` / `max_switch_per_hour` |
| `dry_run` | 首次部署保持 `true`，确认日志里的目标合理后再改 `false` |

## 运维

- **mihomo 重启或订阅更新后**，组会被重置回 yaml 里的默认值；本服务下一轮会把最优节点写回来，这是设计预期。
- **已建立的连接不会因切换组而迁移**，新连接才走新节点。
- 容器重启后策略状态（冷却、切换次数）清零，最多可能导致一次多余切换。
- Prometheus 指标都以 `mihomo_pilot_` 开头，`/metrics` 是唯一推荐的采集入口。
- 长稳性采样：`tools/soak.sh` 每 10 分钟往 `/root/mihomo-pilot/soak.log` 追加一行内存/健康状态/`status=`（cron 已装好）；`/api/status` 的 `status` 才说明最近一轮是否正常（`/healthz` 200 不代表 controller 可用）；跑够 24h 后 `tail -20 soak.log` 就是 soak 数据。
  升级注意：在 Windows 上打 tar 包会丢执行位，覆盖 tools/ 后要重新 `chmod +x /root/mihomo-pilot/tools/soak.sh`，否则 cron 每 10 分钟静默失败（实测踩坑：soak.log 停在旧时间戳，logread 里每 10 分钟一条 cron.err）。

### 验证工具（`tools/`，都在开发机上跑，不参与容器运行）

| 脚本 | 用途 |
| --- | --- |
| `summarize_round.py` | 把 `--once` 的 JSON 摘要成一张表 |
| `ttfb.py` / `ttfb_compare.py` | 从开发机量 TLS 首字节（直连 / 显式代理两条路径对比） |
| `collect_cycles.py` | 定时抓 `/api/status` 落盘，用于 G2/G4 判读 |
| `show_status.py` | 把状态 JSON 打印成组/决策/历史摘要 |
| `jitter_replay.py` | G3：用真实测量快照回放 ±30%/±50% 抖动，统计切换与误切 |
| `jitter_proxy.py` | G3 真机注入：链式代理给每个探测请求叠加 0–54ms 随机延迟 |
| `g3_live.py` | G3 真机实验：先跑基线真值，再注入噪声跑 20 轮，统计误切（`--jitter/--baseline-rounds`） |
| `secret_scan.py` | 凭据/隐私扫描：工作区、全部 Git 历史、远端镜像三档规则，命中即非零退出（CI 用 `--tracked-only`） |
| `fake_controller.py` | G9：故障注入代理，让 `PUT /proxies` 按需失败（`put500` / `putfail2`） |
| `soak.sh` | 长稳采样（在路由器上由 cron 调用） |

## 升级 / 回滚 / 卸载

```bash
# 升级（改了源码或想重建镜像）：重建并替换容器，mihomo 的组状态不受影响，下一轮重新评估
cd /root/mihomo-pilot && docker compose up -d --build

# 回滚：把镜像 tag 换回上一版再 up。本项目只依赖 mihomo API，回滚不需要动路由器配置
docker tag mihomo-pilot:0.0.9 mihomo-pilot:current && docker compose up -d

# 卸载：停容器 + 删本地镜像（/overlay 增量约 78MB 一并回收）
docker compose down --rmi local
rm -rf /root/mihomo-pilot        # 再删配置与 soak.log
```

实测（2026-12-05）：`down --rmi local` → `up -d --build` 全流程通过，重建出来的镜像 ID 与首次构建**完全相同**，39 秒内恢复 `healthy` 并跑完第一轮。

## 安全

- 威胁模型、2026-12-05 的凭据泄露事件与处置、加固建议：见 [`SECURITY.md`](SECURITY.md)。
- 提交前扫描：`git config core.hooksPath .githooks`（命中 `secret` 直接拦下）；CI 另有 `secrets` job 扫全历史。
- 轮换控制器口令时注意：它由 OpenClash 的 uci 决定（`openclash.config.dashboard_password`、
  `openclash.@authentication[0].password`），**改 yaml 会在重启时被覆盖**。

## 已知限制

- 只支持 mihomo / Clash.Meta 的 API；老 Clash Premium 没有 `/proxies/{name}/delay`。
- 探测端口被 `authentication:` 保护时必须配置 Basic 认证，否则每轮都失败（日志会明说 407）。
- 端到端探测本身也占带宽（每节点每轮 `samples` 个小请求），别把 `samples` 调到 10 以上。
- 只按一个探测 URL 排序：单站点质量不等于全局质量，建议配成你最在意的那个站点。
- **测量期会短暂钉住组**：每个候选节点会被临时设为组目标再测完整 TLS，测量完还原。约 10–13% 的周期时间里，新建连接可能落到候选节点（已建立的连接不受影响）。用 `top_n` / `samples` / `interval_s` 控制暴露面。
- **抖动注入是单侧的**（`G3` 已做真机注入）：`tools/jitter_proxy.py` 叠加 `180ms × U(−0.3,+0.3)` 并截断负值，等价于「偶发延迟尖刺」；20 轮注入 0 误切，但没有模拟「节点突然变快」或丢包形态。
- **还原重试仍可能失败**（`B12`）：测量结束把组还原回去时最多重试 3 次；仍失败则组会停在候选节点，面板显示"还原失败"横幅，靠下一轮纠正。
- **开机自启未验证**（`B03`）：容器 `restart: unless-stopped`，但没做过路由器重启验证。
- **未做 24h soak**（`B06`）：内存数据来自约 20 分钟样本。
- 验收结论见 `docs/09-acceptance.md`：`G9`（写失败注入）与 `G3`（抖动注入）都有真机证据；`B03` 重启自启未验证、`B06` 长稳样本还不够长。

## 许可

MIT，见 [LICENSE](LICENSE)。

## 设计文档

`docs/` 下是按 dayu 流程维护的项目文档：需求 `02-requirements.md`、决策 `01-decisions.md`、
可行性实测 `03-feasibility.md`、证据 `07-evidence-log.md`、验收 `09-acceptance.md`。
`docs/00-index.md` 是一屏入口。
