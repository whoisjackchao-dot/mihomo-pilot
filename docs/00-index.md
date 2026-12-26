# mihomo-pilot

> 本文件是**唯一入口**。任何会话的第一步是读它，然后按需加载分册。**保持一屏**，超了删摘要不删指针。

## 当前状态

| 字段 | 值 |
| --- | --- |
| 版本 | `v0.1.0`（已发布：<https://github.com/whoisjackchao-dot/mihomo-pilot>，tag `v0.1.0`） |
| 阶段 | 阶段 5 交付完成；`M4` 已发布（`PUBLISH.md` 记录所用流程）；2026-12-23 订阅改名事故后补 `group_discovery: rule` 与 soak `status=`（`E34`–`E37`） |
| 运行中 | `192.168.31.138` 上 Docker 容器 `mihomo-pilot`（host 网络，`restart: unless-stopped`，`dry_run: false`，周期 120s，含还原重试与面板横幅） |
| 面板 | `http://192.168.31.138:8787/`、`/api/status`、`/metrics`、`/healthz` |
| 验收 | `G1`(修订后)/`G2`/`G3`(真机注入)/`G4`/`G5`/`G6`/`G7`/`G8`/`G9`(真机注入) 通过 → 见 `09-acceptance.md` |

## 现在的行为（一句话）

每 120s：按 API 延迟初筛 → 按地区保底取 6–10 个候选 → 逐个临时钉住并测 `https://www.google.com/generate_204` 的完整 TLS 首字节（2 次取中位）→ 还原 → 对托管组（`groups` 显式白名单，或 `group_discovery: rule` 从 `/rules` 自动发现共享出口 Selector，本订阅现为 `🔰代理出口`），只有连续 2 轮同一目标且改善 > 40ms 才 `PUT` 过去。

## 已冻结的契约

| 契约 | 文件 |
| --- | --- |
| 控制器只读/只写 5 个端点、写边界五条 | `contracts/M1-controller.md` |
| 配置键、默认值、加载顺序、内置排除清单 | `contracts/M1-config.md` |
| 探测必须 HTTPS、初筛按地区保底、钉住测量 | `ADR-002` / `ADR-003` / `ADR-004` |

## 待办（按优先级）

1. ~~`B03`~~ **已通过（2026-12-05 10:48 真机重启）**：dockerd/cron/容器均自启，pilot 自动重连并收敛，见 `07-evidence-log.md` `E31`。
2. ~~`B06`~~ **已通过**：soak 覆盖 2026-12-12 18:30 → 2026-12-23 08:20（10.6 天，1523 行），healthz 全 200、内存 60–89MiB 无增长；教训：healthz 200 掩盖了 12-20 起的 `controller_error`，soak 已加 `status=` 字段（`E37`）。升级后注意 `chmod +x tools/soak.sh`。
3. `B03` 之外的安全加固：SSH `root/root` 改强口令/密钥、`8787` 面板鉴权（`Q07`）、`9090/7893/8787` 防火墙限 LAN 段（见 `SECURITY.md`）。
4. `B12` 还原重试仍失败时组会停在候选节点（已有面板提示，无自动二次纠正）。
5. `Q07` 面板鉴权、`Q09` 探测 URL 长期是否以 google 为准。

## 文档地图

| 文件 | 内容 |
| --- | --- |
| `01-decisions.md` | 决策登记 `Q01`–`Q10`（含批准记录） |
| `02-requirements.md` | 需求 `R01`–`R12`、验收门槛 `G1`–`G9`、测量口径 |
| `03-feasibility.md` | 环境基线、分层证据、缺口台账 `B01`–`B12` |
| `04-adr.md` | ADR 索引 |
| `contracts/` | 契约冻结 |
| `05-plan.md` | 里程碑 `M1`–`M4`、DoR、外部授权表 |
| `06-test-matrix.md` | 67 条用例与需求追踪矩阵 |
| `07-evidence-log.md` | `T/C/H/D` 证据 `E01`–`E38` |
| `08-readiness.md` | 开发就绪核查 |
| `09-acceptance.md` | 逐条验收与未执行项 |
| `10-delivery.md` | 交付清单 |
| `SECURITY.md` | 威胁模型、2026-12-05 凭据泄露事件与轮换记录、扫描工具用法 |
| `11-security-audit-2026-12-26.md` | 安全审计：凭据/订阅信息扫描、依赖漏洞（starlette→修复）、bandit 研判、节点名脱敏记录 |

---

## 交接

- **完成**：阶段 0–5 文档、`M1` 契约、`M2` 实现（67 测试）、`M3` 真机验收（含自动切换、`nft` 故障注入、`G9` 写失败注入、写边界快照）、容器部署于 `.138`、`M4` 发布到 GitHub（tag `v0.1.0`，单发布提交）；2026-12-23 订阅改名事故后补 `group_discovery: rule`（免改 `groups`）与 soak `status=`。
- **关键事实**：目标机 mihomo v1.19.33，controller `127.0.0.1:9090` secret `<CONTROLLER_SECRET>`（**2026-12-05 已轮换**，由 uci `openclash.config.dashboard_password` 决定，改 yaml 无效），代理口 `7893` 需 Basic 认证（yaml `authentication:` 来自 uci `@authentication[0]`）；路由器上**没有 python3**，解析 JSON 要在 Windows 侧做；远端仓库 <https://github.com/whoisjackchao-dot/mihomo-pilot>，推送凭据存于 Windows 凭据管理器（`LegacyGeneric:target=git:https://github.com`），**不要写进 `.git/config`**。
- **不要重复询问**：Python+FastAPI、三组托管、延迟初筛+端到端复测、只读面板+metrics、允许真实写、`mihomo-pilot`+MIT、Docker host 网络、不改 yaml。
- **已知不可信**：客户端跨 2.4GHz Wi-Fi 的延迟不代表容器内基线；API 延迟不代表体感；吞吐不可比（`B01`）；`iptables` 在 iStoreOS 24.10 上不生效，注入要用 `nft`（`B09`）。
