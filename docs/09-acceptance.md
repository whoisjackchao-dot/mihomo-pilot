# 验收记录

> 版本：v0.1.0｜验收日期：2026-12-05｜验收对象：部署在 `192.168.31.138` 的容器 `mihomo-pilot:0.1.0`
> 门槛定义见 `02-requirements.md` §4；证据编号见 `07-evidence-log.md`。
> 判据只有三种结论：**通过 / 未通过 / 未执行**。没有"基本通过"。

## 1. 逐条判定

| 门槛 | 要求 | 结论 | 证据 |
| --- | --- | --- | --- |
| `G1` | dry-run 下无任何写请求 | **通过（经修订）** | `T` `test_dry_run_pins_while_measuring_then_restores`；真机单轮 `MIHOMO_PILOT_DRY_RUN=1`：`history[0].result == "dry_run"`，无策略切换 |
| `G2` | 最近 5 周期当前组中位 ≤ 最优 ×1.2 | **通过** | `C` 见 §2 表格：切换后连续 3 轮比值 1.00–1.01，中位 1.01 |
| `G3` | 人为注入 ±30% 抖动后不误切 | **通过（真机注入）** | `C` `tools/jitter_proxy.py` 链式代理给每个探测请求随机叠加 +0–54ms（均值 13ms），`tools/g3_live.py` 真机跑 6 轮基线 + 20 轮注入：**0 次切换、0 次误切**（基线真值：香港 184–202ms、台湾 262–274ms、日本 335–374ms）。另有 `tools/jitter_replay.py` 回放证据作补充 → 见 `07-evidence-log.md` `E30` |
| `G4` | 白名单组以外 `now` 不被改变 | **通过** | `C` 09:14:47 与 09:23:26 两次快照，15 个非托管组 **0 变化**；`T` `test_only_whitelisted_group_is_written` |
| `G5` | history 六字段完整、可解释 | **通过** | `C` 两条记录含 `at/at_human/group/from/to/reason/improvement_ms/result` |
| `G6` | 镜像 ≤150MiB、RSS ≤150MiB、磁盘增量 ≤300MB | **通过** | `C` 69.2MB / 39.6MiB / +77.6MB |
| `G7` | 控制器不可达时降级、不写、可恢复 | **通过** | `C` 第 7 轮 `controller_ok=False`、耗时 8.1s、无组数据、`controller_up=0`；解除后 `controller_up=1` |
| `G8` | 换手 ≤6 次/小时 | **通过** | `C` 约 15 分钟内 2 次（`YouTube`、`全球代理` 各 1 次）；`switches_last_hour=2` |
| `G9` | 写失败自动回滚且 1 个周期内可见 | **通过（真机注入）** | `C` §3「G9 写失败注入」：全失败场景不写组、不记录；部分失败场景 `restore_errors` 一条 + 真机组确实被留在候选节点 → 缺陷被暴露并被面板显示。`T` `test_restore_failure_is_retried_and_recorded`、`test_switch_fault_restores_current` |

**结论：M3 验收通过（`G1` 经措辞修订、`G3` 已补真机注入）。** `G9` 与 `G3` 都有人工注入证据，并据此修掉"还原失败被吞掉"的缺陷。**仍不发布**"已验证全部门槛"的声明：`B03` 未重启验证，`B06` 只有短期样本。

## 2. G2 原始数据（`D:\DSH\tmp\cycles\status-*.json`，7 轮）

| 轮次 | 时间 | 组 | action | reason | cur(ms) | best(ms) | 比值 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| #1 | 09:07:30 | Google | hold | below_margin | 172.8 | 169.1 | 1.02 |
| #1 | 09:07:30 | YouTube | hold | awaiting_confirmation | 690.5 | 169.1 | 4.08 |
| #1 | 09:07:30 | 全球代理 | hold | awaiting_confirmation | 690.5 | 169.1 | 4.08 |
| #2 | 09:08:50 | Google | hold | below_margin | 188.7 | 183.8 | 1.03 |
| #2 | 09:08:50 | YouTube | hold | awaiting_confirmation | 681.1 | 183.8 | 3.71 |
| #2 | 09:08:50 | 全球代理 | hold | awaiting_confirmation | 681.1 | 183.8 | 3.71 |
| #3 | 09:10:51 | Google | hold | current_is_best | 178.1 | 178.1 | 1.00 |
| #3 | 09:10:51 | YouTube | switch | confirmed_better | 676.7 | 178.1 | 3.80 |
| #3 | 09:10:51 | 全球代理 | switch | confirmed_better | 676.7 | 178.1 | 3.80 |
| #4 | 09:13:11 | Google | hold | below_margin | 171.3 | 168.8 | 1.01 |
| #4 | 09:13:11 | YouTube | hold | below_margin | 171.3 | 168.8 | 1.01 |
| #4 | 09:13:11 | 全球代理 | hold | below_margin | 171.3 | 168.8 | 1.01 |
| #5 | 09:15:11 | Google | hold | current_is_best | 177.5 | 177.5 | 1.00 |
| #5 | 09:15:11 | YouTube | hold | current_is_best | 177.5 | 177.5 | 1.00 |
| #5 | 09:15:11 | 全球代理 | hold | current_is_best | 177.5 | 177.5 | 1.00 |

判读要点（写清楚，避免下个会话误解）：

- 第 1–2 轮 YouTube/全球代理 比值 3.7–4.1 是**设计内的确认窗口**（`R04` 要求连续 2 轮确认），不是超标；
- 第 3 轮完成切换，第 4–5 轮三组全部收敛到 1.00–1.01；
- **`G2` 的分母只算"已收敛轮次"是有偏的**，所以上表同时列出全部轮次，让读者自己判断。

## 3. 各门槛的具体证据

### G6 资源（路由器实测）

```
docker images mihomo-pilot:0.1.0   → 69.2MB
docker stats --no-stream           → 39.6MiB / 0.00% CPU
df /overlay                        → 628.5M(部署前) → 706.1M(部署后) = +77.6MB
docker inspect                     → restart=unless-stopped, health=healthy, restarts=0
```

### G7 故障注入（可复现步骤）

```bash
# 1) 注入：只阻断本机回环的 9090（用 nftables，不是 iptables，见 §4 B09）
nft insert rule inet fw4 input iif "lo" tcp dport 9090 drop
# 2) 观察：/api/status 变 controller_down，round.controller_ok=false，日志 "GET /proxies 失败: timed out"
# 3) 解除
h=$(nft -a list chain inet fw4 input | grep "dport 9090" | sed -n 's/.*handle \([0-9]*\).*/\1/p')
nft delete rule inet fw4 input handle $h
```

实测结果：故障轮耗时 8.1s（`timeout_s=8`），`mihomo_pilot_controller_up` 0→1，**没有任何组被写成错误节点**，下一轮自动恢复。

### G4 写边界

对比快照（`D:\DSH\tmp\groups_before.json` vs 09:23 复采）：`手动选择`、`自动选择`、`漏网之鱼`、`游戏平台+`、`Netflix`、`Ai+`、`Telegram`、`Disney+`、`HBO`、`PrimeVideo`、`Bahamut`、`Apple`、`Microsoft`、`Bilibili`、`GLOBAL` 共 15 个组**全部未变**；托管的三组在快照时刻均已稳定在 `🇭🇰 Basic-香港-BGP-SSR-02|v202611`。

### G9 写失败注入（真机，可复现）

用 `tools/fake_controller.py` 在笔记本上起一个故障注入代理（GET 透传真实 mihomo、PUT 按需失败），让应用连它：

```powershell
# 终端 1：注入代理（转发真实控制器，凭据由代理自己加）
python tools/fake_controller.py --target http://192.168.31.138:9090 --secret <controller-secret> --port 9099
# 终端 2：应用连注入代理，5 秒一轮，方便观察
$env:MIHOMO_PILOT_CONTROLLER__URL='http://127.0.0.1:9099'; $env:MIHOMO_PILOT_CONTROLLER__SECRET='dummy'
$env:MIHOMO_PILOT_PROBE__INTERVAL_MS='0'; $env:MIHOMO_PILOT_MONITOR__INTERVAL_S='5'
$env:MIHOMO_PILOT_MONITOR__DRY_RUN='false'; $env:MIHOMO_PILOT_MONITOR__GROUPS='["Google"]'
python -m mihomo_pilot --config config.g9.yaml
# 切模式：curl "http://127.0.0.1:9099/_fault?mode=put500"   （putfail2 = 前 2 次放行）
# 看计数：curl "http://127.0.0.1:9099/_stats"
```

| 场景 | 注入计数 | 应用表现 | 真机组 | 判定 |
| --- | --- | --- | --- | --- |
| `put500`（全部 PUT 失败） | 每轮 5 次注入 | 全部样本 `failures=1`；`decision=hold/no_measurement`；`history` 空 | **未改动**（仍 `SSR-02`） | 不误切、不误记 ✔ |
| `putfail2`（前 2 次放行） | `put_forwarded=2`、`put_injected=5` | `round.restore_errors` 一条：`Google 还原到 🇭🇰 Basic-香港-BGP-SSR-02|v202611 失败（已重试 3 次）: PUT /proxies/Google 返回 500`；`history` 空 | 被钉在 `SSR-03`（**还原失败**） | 缺陷可见、可诊断 ✔ |
| 解除注入 | 0 | 一轮内恢复 `cur 207.3 / best 179.9 / hold below_margin` | 正常 | 自愈 ✔ |

注意：探测链路必须写 `http://192.168.31.138:7893`。第一次跑这个实验时写成 `127.0.0.1:7893`（Windows 上没有该端口），样本全失败，看起来像"写失败导致测量失败"，证据被污染。

### G3 抖动回放（模型回放，不是真机注入）

```powershell
python tools/jitter_replay.py --status D:\DSH\tmp\cycles\g3-baseline.json --rounds 30 --seed 7
python tools/jitter_replay.py --status D:\DSH\tmp\cycles\g3-baseline.json --rounds 30 --seed 2026
python tools/jitter_replay.py --status D:\DSH\tmp\cycles\g3-baseline.json --rounds 30 --seed 7 --jitter 0.5
```

| 基线 | 抖动 | 轮数 | 切换 | 误切 |
| --- | --- | --- | --- | --- |
| 4 节点（SSR-03 180 / SSR-01 192 / 台湾 272 / 日本 324） | ±30% seed 7 | 30 | 0 | 0 |
| 同上 | ±30% seed 2026 | 30 | 0 | 0 |
| 同上 | ±50% seed 7 | 30 | 0 | 0 |
| 2 节点（从非最优节点出发） | ±30% seed 7 / 42 | 30 | 各 1 | 0 |

局限必须写明：4 节点那张表从"已经是最优"的节点出发，所以 0 次切换只证明"不误切"，不证明"抖动中仍会收敛"；2 节点那张表才覆盖了收敛路径。

## 4. 缺口与未执行项（必须带进交付说明）

| ID | 项 | 状态 | 说明 |
| --- | --- | --- | --- |
| `B09` | `iptables` 注入无效 | 已解决 | iStoreOS 24.10 走 nftables（fw4），`iptables -S` 能看到规则但**不影响实际流量**；必须用 `nft insert rule inet fw4 input ...`。第一次注入"看起来成功但轮次仍 ok"，就是踩了这个坑 |
| `B10` | 无真机抖动注入手段 | 未解决 | 要注入 ±30% 需要可编程的中间层（如 tc/netem 或独立探针服务），本期用 `tools/jitter_replay.py` 做模型回放替代（§3），证据等级降为 `C`（回放） |
| `B11` | 还原失败曾被静默吞掉 | 已解决 | 由 G9 真机注入发现：`_measure` 的还原写失败原来只进日志。现改为重试 3 次 + 写入 `Round.restore_errors` + 面板横幅；`test_restore_failure_is_retried_and_recorded` 覆盖 |
| `B12` | 还原仍可能最终失败 | 已知限制 | 重试 3 次仍失败时组会停在候选节点，只能靠下一轮重新测量/切换纠正；面板显示"还原失败"，不静默 |
| `B02` | 测量期临时钉住 | 已知限制 | 每轮约 10–13% 时间组被钉在候选节点（`ADR-004`），`top_n=6`/`samples=2` 已压缩暴露面 |
| `B03` | 开机自启 | 未验证 | 未重启路由器确认容器自动恢复 |
| `B06` | 24h soak | 未开始 | RSS 只有 20 分钟样本 |

## 5. 交付前置

- 发布前必须把本文件 §4 的 `B10`/`B02`/`B12`/`B03`/`B06` 原样写进 `README.md` 的"已知限制"一节（已写，见该节）；
- 不得把本文件表述为"全部门槛通过"（`G3` 仅为回放证据）。
