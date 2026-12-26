# 证据日志

本文件只记录**做过的动作与实测结果**，不写结论性承诺。证据级别见 `02-requirements.md`。

## 目录组织

- `evidence/`（未提交仓库）：`--once` 的 JSON 输出、stderr 日志、`ttfb.py` 输出
- 本文件：E 表（环境/实验编号）+ 执行记录（带时间戳）
- 时间统一 `Asia/Shanghai`，机器时钟为准

## T 类故事证据

| 编号 | 故事 | 类型 | 命令/位置 | 结果 | 级别 |
| --- | --- | --- | --- | --- | --- |
| T01 | R01 部署 | 手工 | `docker compose up -d --build` on .138 | 见执行记录 2026-12-05 09:2x | H |
| T02 | R02 探测 | 手工 | `python -m mihomo_pilot --once` | 11–13 节点测到 TLS 端到端值 | H |
| T03 | R03 切换 | 手工 | `--once` + `/connections` | 见 C06 | H |

## C/H/D 证据（叠层分别填写）

### C 类（源码/接口契约）

| 编号 | 主张 | 依据 | 级别 |
| --- | --- | --- | --- |
| C01 | mihomo 资源类型名是 `Vmess`/`Vless`/`Wireguard`（非文档写法） | `/proxies` 实测 + 修复前测试失败 | 源码/实测 |
| C02 | fake-ip 下 `198.18.0.8:443` 由 mihomo 吃下，客户端 DNS 指向 .138 即可 | 直连 200 实测 | 实测 |
| C03 | 组被指向组时（`Google → 自动选择`）必须解析到具体节点才能比较 | `test_group_entries_are_reported` | 测试 |
| C04 | 写组只接受 `PUT /proxies/{group}` + `{"name": node}`，返回 204 | 假控制器契约测试 + 真机 204 | 测试/实测 |
| C05 | `authentication:` 段对 `port`/`socks-port`/`mixed-port` 全部生效，缺凭据 407 | 真机 407/204 对照 | 实测 |
| C06 | 已建立连接不随切组迁移；只有新连接走新节点 | 切换后 `/connections` 仍显示旧节点，新 `ttfb.py` 采样变快 | 实测 |

### H 类（真实环境实测）

| 编号 | 实验 | 方法 | 结果 | 级别 |
| --- | --- | --- | --- | --- |
| E01 | Docker 可用性 | `docker info` | 27.3.1 / overlay2 / extfs | 实测 |
| E02 | 镜像拉取 | `docker pull alpine:3.20` | 成功 7.81MB，registry 直连 401@0.77s | 实测 |
| E03 | 磁盘余量 | `df -h` | `/overlay` 1.9G，可用 1.3G | 实测 |
| E04 | 控制器可达 | `GET /version` | v1.19.33（with_gvisor） | 实测 |
| E05 | 探测端口 | `curl -x 127.0.0.1:7893` 带/不带凭据 | 204 / 407 | 实测 |
| E06 | 50 节点 API 延迟扫描 | `monitor.py sweep` | 美国节点-A 38ms … US【优化】197ms | 实测 |
| E07 | 端到端横评（旧脚本，HTTP 204） | `bench.py` | 香港节点-B 181ms / US 810ms | 实测 |
| E08 | 初筛偏差 | 首版 `top_n=4` 按 API 延迟取前四 | 候选全是美国节点（414–622ms），香港节点根本没进复测 | 实测 |
| E09 | 分区保底修复 | `shortlist(per_region=2, top_n=10)` 后重跑 | 测到 11 节点，HK 104.8ms 首次出现 | 实测 |
| E10 | 明文 204 的度量失真 | 同一节点、同一时段：`http://gstatic` 177ms vs `https://google` 429ms | 明文只花 1 RTT，判不出 TLS 慢的节点 | 实测 |
| E11 | TLS 拆解 | `curl -w tls=%{time_appconnect}` | google 620ms / gstatic 133ms / wikipedia 458ms / github 453ms | 实测 |
| E12 | 真实收益 | 切换前 Windows→google 中位 815–930ms；切到 香港节点-A 后 201ms | 4.5× 改善，见 C/H 记录 | 实测 |
| E13 | 假节点 | `/proxies` 里混有 `Expire:`/`Sync:`/`Traffic:`/`官网` 条目 | 已加入默认 exclude | 实测 |

### D 类（文档/官方）

| 编号 | 主张 | 来源 | 级别 |
| --- | --- | --- | --- |
| D01 | mihomo external-controller 支持 `GET /proxies`、`GET /proxies/{name}/delay`、`PUT /proxies/{name}` | mihomo RESTful API 文档 | 官方文档 |
| D02 | Docker `network_mode: host` 在 Linux 上让容器共享宿主网络栈 | Docker 文档 | 官方文档 |

## 执行记录

| 时间 | 命令 | 结果 | 备注 |
| --- | --- | --- | --- |
| 2026-12-05 08:56 | `python -m mihomo_pilot --once`（HTTP 204 探测，top_n=4） | 9.3s，5 节点，`awaiting_confirmation`，改善 189ms | E08 发现点 |
| 2026-12-05 08:57 | 同上 + `per_region=2, top_n=10` | 10.2s，11 节点，best=香港节点-F 104.8ms | E09 |
| 2026-12-05 08:58 | `config.live-test.yaml --once`（真实写入） | 切 `美国节点-C【优化】`→`香港节点-E`，Windows 中位 815ms（未改善） | 引出 E10 |
| 2026-12-05 08:59 | `curl -w tls=…` 逐站点拆解 | gstatic 133ms / google 620ms / wiki 458ms | E11 |
| 2026-12-05 09:00 | 探测 URL 换成 `https://www.google.com/generate_204` 重跑 | 13 节点，香港节点-D 179.8ms，香港节点-E 429ms | 排序变了，说明明文探测不可信 |
| 2026-12-05 09:01 | `config.google-live.yaml --once`（真实写入） | 切到 `香港节点-A` 182.6ms；Windows 中位 **201ms** | E12 |
| 2026-12-05 09:0x | `python -m pytest` | 52 passed | 与 `06-test-matrix.md` 对应 |

## 状态变更记录（追加）

- 2026-12-05 09:01 默认探测 URL 从 `http://gstatic` 改为 `https://google`（原因 E10/E11），属需求 R11 的口径收紧，已回写 `02-requirements.md` 与 `config.example.yaml`。
- 2026-12-05 09:01 候选初筛从"纯 API 延迟前 N"改为"按地区保底 + 总上限"（原因 E08/E09），新增 `probe.per_region`，已回写配置示例与 ADR-003。

## 验收期证据（2026-12-05 09:07–09:23，用于 `09-acceptance.md`）

| 编号 | 主张 | 获取方式 | 级别 |
| --- | --- | --- | --- |
| E14 | 程序能自行把 `YouTube`/`全球代理` 从 676.7ms 的美国节点切到 178.1ms 的香港节点，并记录六字段历史 | 容器 `/api/status`（09:10:21，`result=applied`，`improvement_ms=498.6`） | 实测 |
| E15 | 控制器不可达时降级不写、可自愈 | 用 `nft insert rule inet fw4 input iif "lo" tcp dport 9090 drop` 阻断：第 7 轮 `controller_ok=false`、8.1s、`controller_up=0`；解除后 `controller_up=1`、三组均 175.3ms | 实测 |
| E16 | 写边界成立 | 09:14:47 与 09:23:26 两次 `/proxies` 快照，15 个非托管组 0 变化 | 实测 |
| E17 | `dry_run=true` 仍会因测量而 `PUT`（7 次），只是决策记为 `dry_run` | 容器内 `MIHOMO_PILOT_DRY_RUN=1 python -m mihomo_pilot --once`，`grep -c "PUT "` = 7，`history[0].result == "dry_run"` | 实测 |

| 时间 | 命令 | 结果 | 备注 |
| --- | --- | --- | --- |
| 2026-12-05 09:14 | `python tools/collect_cycles.py --minutes 14` | 7 轮状态落盘 `D:\DSH\tmp\cycles\` | 供 `G2` 判读 |
| 2026-12-05 09:19 | `nft insert rule inet fw4 input iif "lo" tcp dport 9090 drop` | 注入成功，`host curl=000`、容器内 `wget` 超时 | **`iptables` 版本无效**（见 B09） |
| 2026-12-05 09:23 | `python -m pytest` | 52 passed, 1 warning, 6.72s | 需先把 `TMP` 指向工作区 |

## 状态变更记录（验收期）

- 2026-12-05 09:23 `R08` 从"不发出写请求"修订为"不发出**策略切换**写请求"：实测干跑仍有 7 次测量钉住 `PUT`（E17）。同步修改 `contracts/M1-config.md` 的 `dry_run` 行、`ADR-004` 的代价一节、`09-acceptance.md` 的 `G1` 判定。
- 2026-12-05 09:23 新增教训：iStoreOS 24.10 的实际防火墙是 nftables（fw4），`iptables -S` 能看到规则但**不生效**；做网络注入必须用 `nft`。

## 交付期证据（2026-12-05 09:26–09:29）

| 编号 | 主张 | 获取方式 | 级别 |
| --- | --- | --- | --- |
| E18 | 卸载与从源码重装可行，且重建镜像可复现（ID 相同） | .138 上 `docker compose down --rmi local` → `up -d --build`：容器与镜像均删除后重建，39s 内 `healthy`、首轮 `controller_ok=true`、重建 ID `sha256:ba583232…` 与首次一致 | 实测 |
| E19 | 开机自启具备静态条件 | `/etc/rc.d/S99dockerd -> ../init.d/dockerd`、`S50cron -> ../init.d/cron` 均存在；容器 `RestartPolicy=unless-stopped` | 实测（静态） |
| E20 | 长稳采样已在跑 | `tools/soak.sh` 经 cron 每 10 分钟写 `/root/mihomo-pilot/soak.log`，首行 `2026-12-05 09:26:54 | 42.98MiB / 3.679GiB 0.35% | healthz=200` | 实测 |

> `E19` 只证明"重启后应该会自启"，**没有真的重启过路由器**；`B03` 仍记为未动态验证。

## 打磨期证据（2026-12-05 09:40–09:52，G9/G3 与发布）

| 编号 | 主张 | 获取方式 | 级别 |
| --- | --- | --- | --- |
| E21 | 全部 `PUT` 失败时应用不写组、不记历史 | `tools/fake_controller.py --mode put500` + 应用指向注入代理：每轮 5 次注入、样本全 `failures=1`、`decision=hold/no_measurement`、`history` 空、路由器 `Google` 仍 `香港节点-A` | 实测 |
| E22 | 钉住成功但还原失败时，组被留在候选节点且现在会报错 | `--mode putfail2`：`put_forwarded=2`、`put_injected=5`、`round.restore_errors` 一条（"已重试 3 次"）、真机组停在 `香港节点-G`、`history` 空 → 修复前这种失败只进日志 | 实测（发现缺陷） |
| E23 | 还原失败在面板与 `/api/status` 均可见 | 面板 HTML 含 `restore_errors` 与"还原失败"；`test_panel_surfaces_restore_errors` | 实测 + 单测 |
| E24 | ±30% 抖动回放不误切 | `tools/jitter_replay.py`：4 节点基线 30 轮 ×（seed 7 / 2026 / ±50%）均 0 次切换；2 节点基线各 1 次切换 0 误切 | 模型回放（非真机注入） |
| E25 | 代码已发布到 GitHub 且远端与本地一致 | `git push` `b5cff42..b4baad0 HEAD -> main`，`ls-tree` 远端 61 个文件，`merge-base == b4baad0` | 实测 |
| E26 | 带还原重试与面板横幅的镜像已在生产运行 | 重新打包上传 → `docker compose up -d --build` → `Up 8 seconds (healthy)`；50s 后 `/api/status` 有 `restore_errors` 键且为空、三组 `hold below_margin` | 实测 |

## 状态变更记录（打磨期）

- 2026-12-05 09:45 `G9` 从"仅单测"升为"真机注入通过"（E21/E22），同时把还原写改为重试 3 次 + `Round.restore_errors`，`B11` 关闭、新增 `B12`（重试仍失败时组会停在候选节点）。
- 2026-12-05 09:45 `G3` 从"未执行"改为"部分通过（回放证据）"，`B10` 措辞改为"无真机抖动注入手段"。
- 2026-12-05 09:52 教训：G9 首次实验探测地址误写成 `127.0.0.1:7893`（Windows 无此端口），样本全失败被误读为"写失败导致测量失败"；改为 `192.168.31.138:7893` 才拿到干净证据。

## 安全事件证据（2026-12-05 10:00–10:12）

| 编号 | 主张 | 获取方式 | 级别 |
| --- | --- | --- | --- |
| E27 | 旧提交（含明文凭据）在重写历史后仍可被 GitHub API 取回 | `GET /repos/.../commits/18a226bbf88a...` → HTTP 200；`raw.githubusercontent.com/.../18a226b/PUBLISH.md` 可取回且两行明文含凭据值；更早的 `859024b`/`af08ca8`/`ecaed9b`/`8ba1caa` → HTTP 422 | 实测 |
| E28 | 仓库（工作区已跟踪文件 + 全历史 + 公开镜像）已无明文凭据 | `python tools/secret_scan.py --repo . --include-history --tracked-only` → secret 0；`--mirror https://github.com/whoisjackchao-dot/mihomo-pilot.git` → 3 个提交、123 个 blob、secret 0 | 实测 |
| E29 | 凭据已轮换且旧值失效 | 改 uci `openclash.config.dashboard_password` 与 `openclash.@authentication[0].password` 后重启：新 secret → 200，旧 → 401；新口令 → 204，旧 → 403；yaml 与 uci 一致；容器重建后 `state ok`、经网关 google 204/231ms | 实测 |

- 2026-12-05 10:07 教训：直接改 `/etc/openclash/*.yaml` 的 `secret`/`authentication` 无效——OpenClash 重启会按 uci 重新生成整个 config。轮换必须改 uci 再重启。
- 2026-12-05 10:09 教训：`Invoke-WebRequest` 在此环境对 404/422 会抛异常且拿不到状态码，判断可用性要用 Python `urllib` 并显式区分 `HTTPError`。

## G3 真机抖动注入证据（2026-12-05 10:03–10:06）

| 编号 | 主张 | 获取方式 | 级别 |
| --- | --- | --- | --- |
| E30 | 探测噪声 ±30% 时策略不误切 | 暂停生产容器后跑 `tools/g3_live.py --baseline-rounds 6 --jitter-rounds 20`：阶段 A 拿到基线真值（香港节点-B 184.2、香港节点-D 201.6、日本 350–374、台湾 262–3354ms 抖动大）；阶段 B 经 `tools/jitter_proxy.py` 注入 112 个请求（均值 13ms、上限 54ms），20 轮全部 `hold`（`current_is_best` / `below_margin` / `awaiting_confirmation`，确认从未凑满 2 次），**切换 0 次、误切 0 次** | 实测（真机注入） |

- 注入形态：`delay = 180ms × U(−0.3, +0.3)`，负值截断为 0 → 实际是"单侧延迟尖刺"（0–54ms），比对称噪声更接近真实网络的偶发重传。
- 2026-12-05 10:00 教训：**两个引擎同时钉住同一个组会互相污染测量**（生产容器在跑时，另一个引擎读到 `now=台湾` 且 `current_e2e_ms=3354.9`，纯属两边抢着钉住/还原）；做真机实验前先 `docker stop mihomo-pilot`，结束后 `docker start`。
- 实验期间的生产中断：10:03–10:06 约 3 分钟（容器停），恢复后 `state ok`、三组均 `香港节点-A` 182ms。

## 交付后证据（B03 与 9.5h 稳定性）

| 编号 | 日期 | 结论 | 证据等级 | 记录 |
| --- | --- | --- | --- | --- |
| `E31` | 2026-12-05 | `B03` 通过：10:48 真机重启 `192.168.31.138`，up 1 min 时 dockerd/cron/openclash 自启，容器 `Up About a minute (healthy)`、`restarts=0`，pilot 自动重连 controller v1.19.33 并开始收敛（`hold/awaiting_confirmation`），经网关 google 204/281ms | 实测 | 重启前后 `docker ps`/`/etc/rc.d/`/`/healthz` 快照 |
| `E32` | 2026-12-05 | 9.5h 稳定性：6 次三组同步切换（0.67 次/h，G8≤6），全部 `confirmed_better`/`applied`、改善 55–737ms、无震荡、`restore_errors=[]`、state 全程 ok；内存 43→71MiB 趋稳 | 实测 | `/api/status` history 与 switch_counts（6+6+6） |
| `E33` | 2026-12-05 | 踩坑：Windows 打 tar 覆盖 `tools/` 丢执行位，cron 每 10 分钟 `Permission denied` 静默失败（soak.log 停更，`logread` cron.err 暴露）；`chmod +x` 后恢复，README 已补升级注意 | 实测 | logread + soak.log 时间戳 |

## 订阅刷新改名事故与修复（2026-12-23）

| 编号 | 日期 | 结论 | 证据等级 | 记录 |
| --- | --- | --- | --- | --- |
| `E34` | 2026-12-23 | 订阅 sync 2026-12-20 13:29:01 后组被改名：`Google`/`YouTube`/`全球代理` 不复存在，新拓扑 `🔰代理出口`(Selector)→`♻️自动选择`(URLTest)/`🔯故障转移`，`🎬ai`/`🎬国外媒体`/`⚓️其他流量`→`🔰代理出口`；pilot 的 `groups` 仍是旧名 → 每轮 `controller_error`（组不存在），策略不生效；**healthz 一直 200**，所以旧 soak 日志看不出故障 | 实测 | `docker logs` 的 `不存在`；`/api/status` `status: controller_error`；soak.log 1523 行 healthz 全 200 |
| `E35` | 2026-12-23 08:24–08:27 | 临时修复：备份 `config.yaml.bak-20261223`，把 `groups` 改为 `["🔰代理出口"]` 重建容器；08:27:04 `SWITCH 🔰代理出口: 🇺🇸 美国节点-B → 🇭🇰 香港节点-B`（提升 476.8ms，applied），`status: ok` | 实测 | `/api/status` history、docker logs |
| `E36` | 2026-12-23 | 规则发现：新增 `group_discovery: rule`（`discover_rule_groups` 取走代理规则链共同经过的最深 Selector，无公共项退回 Match 链末 Selector）；真机 `/rules`（1646 条）+ `/proxies` 快照上计算得 `['🔰代理出口']`；本地 **66 passed**（新增 11 条：discover 6 / config 3 / engine 2） | 实测（真机快照）+ T | `D:\DSH\tmp\rules.json`、`D:\DSH\tmp\px.json`；`07` 下方命令 |
| `E37` | 2026-12-23 10:34 | 部署增量：config 改为 `groups: []` + `group_discovery: rule`；`docker compose up -d --build` 重建容器（镜像 `sha256:44fa15c5…`，69.3MB，healthy）。`/api/status`：`status: ok`、`groups: ["🔰代理出口"]`、`configured_groups: []`、`group_discovery: rule`、首轮 `controller_ok: true`、decision hold `current_is_best`（香港节点-D，176.2ms）；soak 10:34:48 行出现 `healthz=200 | status=ok` | 实测 | `/api/status`、`docker ps`、`soak.log` |
| `E38` | 2026-12-23 10:47 | CI `image` job 首跑失败（exit 7）：`config.example.yaml` 里 `group_discovery: off` 被 PyYAML（YAML 1.1）解析成布尔 `False` → 启动 `ConfigError: group_discovery 只能是 ('off', 'rule') 之一，实际是 'false'` → 容器退出、healthz 连不上。修复：示例加引号 `"off"`；`parse_config` 把布尔 `False` 归一为 `"off"`；新增 cfg-13，**67 passed** | 实测（CI 日志）+ T | `D:\DSH\tmp\ci-image-951e437.log` |

- 教训（2026-12-23）：应用"进程活着"的健康检查（healthz 200）不等于业务正常；soak 必须记录 `/api/status` 的 `status`。同因：订阅刷新会改 group 名，写死的 `groups` 会在刷新后静默失效——用 `group_discovery: rule` 从 `/rules` 自动发现。
- 2026-12-23 本地验证命令：`python -m pytest -o addopts= -q` → `66 passed, 1 warning in 8.55s`；真机快照验证：`discover_rule_groups(json(px)['proxies'], json(rules)['rules']) == ['🔰代理出口']`。

## 安全审计（2026-12-26）

| 编号 | 日期 | 结论 | 证据等级 | 记录 |
| --- | --- | --- | --- | --- |
| `E39` | 2026-12-26 | 安全升级部署：`requirements.txt` 升级为 `fastapi>=0.168,<0.170` + `starlette>=1.6.0,<2.0`（修复 starlette 0.48.0 的 12 条公告，`pip-audit` 12→0，新依赖下 `pytest` 67 passed）；传 `.138` 后 `docker compose up -d --build` 重建（镜像 `sha256:ffe057e8…`，healthy）。`docker exec pip list`：fastapi 0.168.5、starlette 1.11.2、uvicorn 0.39.0、pydantic 2.14.4、httpx 0.28.1、anyio 4.16.0。同轮 `docker-compose.yml` 加 `cap_drop: ALL` 与 `no-new-privileges:true` 后容器正常启动；`/api/status`：`status: ok`、`groups: ["🔰代理出口"]`、`group_discovery: rule`、首轮 `controller_ok: true`、decision hold `below_margin`（当前 182.7ms）。CI 加 `permissions: contents: read`、Actions 固定 SHA、`audit` job；仓库内订阅派生节点显示名已脱敏（见 `11-security-audit-2026-12-26.md`） | 实测 + T | `.138` 的 `docker ps` / `docker exec pip list` / `/api/status`；本地 `pip-audit` 输出、`pytest` |
