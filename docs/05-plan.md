# 里程碑入口（MEC）与 Definition of Ready

> 日期：2026-12-05｜版本：v0.1｜覆盖：v0.1.0 交付

## 安全事件（2026-12-05）

开发期文档把真实凭据当自查关键字提交并推送，随后重写历史（单发布提交）并轮换凭据。全过程、证据与残余风险见 `SECURITY.md`、`07-evidence-log.md` `E27`–`E29`。

## 1. 节点序列

| 里程碑 | 内容 | 状态 |
| --- | --- | --- |
| M1 | 契约冻结（配置契约、控制器契约、写入边界） | 已完成（2026-12-05） |
| M2 | 核心实现：候选筛选 / 探测 / 策略 / 引擎 / 面板 / 指标 | 已完成（55 测试通过） |
| M3 | 真机验证：构建镜像、部署到 .138、真实切换、门槛判定 | 已完成（`09-acceptance.md`：8 通过 / `G3` 仅回放） |
| M4 | 开源发布：README / LICENSE / CI / 首次提交 / 推送 | 已完成：2026-12-05 推送到 <https://github.com/whoisjackchao-dot/mihomo-pilot>，`main` + tag `v0.1.0`（未发 GitHub Release） |

## 2. 里程碑卡片

### M1：契约冻结

- 交付物：`docs/contracts/M1-config.md`、`docs/contracts/M1-controller.md`
- 冻结时同时确认：只有 `PUT /proxies/{group}` 一种写操作；写入对象必须属于 `groups` 白名单
- 完成判据：契约测试 `eng-03`/`eng-06` 通过

### M2：核心实现

- 交付物：`src/mihomo_pilot/*`、`tests/*`、`config.example.yaml`
- 完成判据：`python -m pytest` 全绿；`--once` 能在真机跑完一轮（E09）

### M3：真机验证（当前）

- 交付物：`09-acceptance.md` 的 G1–G7 判定表 + 证据编号
- 完成判据：G1/G4/G5/G6/G7 有实测结论；G2 至少 5 个周期数据；G3 若无法注入抖动必须写明"未执行"
- 已知未达：G3（±30% 抖动注入）尚未执行；G2 数据采集中

### M4：开源发布

- 交付物：GitHub 仓库（MIT）、CI 通过、README 含真实数据
- 前置：用户确认仓库名与是否公开；本机 `git` 2.54.0 可用，无远端凭据

## 3. Definition of Ready（故事开工前）

| 条目 | 本次状态 |
| --- | --- |
| 需求编号明确（R01–R12） | 是 |
| 验收门槛可测量（G1–G7） | 是（G3 需注入手段） |
| 依赖在目标主机可用 | 是（Docker 27.3.1、compose v2.39.1、网络可达） |
| 写入边界已批准 | 是（Q01–Q06） |
| 回滚手段明确 | 是（`docker compose down`；策略状态在内存，重启即清） |
| 不影响用户的证明手段 | 部分（`dry_run` + ADR-004 的"代价"说明） |
| 证据记录位置已定 | 是（`07-evidence-log.md` + `evidence/`） |

### 3.1 常量批准前置

`margin_ms=40`、`confirmations=2`、`cooldown_s=300`、`max_switch_per_hour=6`、`per_region=2`、`top_n=6`、`samples=2`、`interval_s=120` 均为可逆配置，属于工程自决；改动需在 `07-evidence-log.md` 记一行。

## 4. 演示记录

| 时间 | 演示 | 观众 | 结果 |
| --- | --- | --- | --- |
| 2026-12-05 09:01 | 切节点后 Windows 打开 google 从 815ms → 201ms | 用户（会话内） | 用户未当场否决，随后要求容器化并发布 |
| 2026-12-05 09:05 | 容器在 .138 上运行、面板可读、健康 | 用户（会话内） | 待用户复核 |

## 5. 需要的外部授权

| 事项 | 状态 |
| --- | --- |
| 在 .138 上启动 Docker 容器 | 已获授权（`Q01`–`Q06` 语境 + 用户明确要求装到 .138） |
| 对线上组执行真实切换 | 已批准（`Q03`） |
| 创建 GitHub 仓库并推送 | **未授权**：需用户给出账号/仓库名，或自行推送 |
| 更换机场订阅 | 不需要 |

## 交付后验证（2026-12-05）

- `B03` 真机重启：通过（`E31`）。
- 9.5h 稳定性：6 次切换全部合规，无还原失败（`E32`）。
- soak 执行位坑已修复并写进 README（`E33`）。

## 交付后增量（2026-12-23）

- 事故：2026-12-20 订阅 sync 后组改名，`groups` 写死的 pilot 每轮 `controller_error`（`E34`）；临时把 `groups` 改成 `🔰代理出口` 恢复（`E35`）。
- 增量 1：`tools/soak.sh` 每行追加 `status=<status>`，不再只看 `healthz=200`。
- 增量 2：`group_discovery: rule` 从 `/rules` 自动发现共享出口 Selector（`ADR-005`、`R13`、`E36`），与显式 `groups` 并集去重。
- 测试：**67 passed**（新增 discover 6 / config 4 / engine 2），`06-test-matrix.md` 已同步。
- 里程碑：不改 `M1`–`M4` 的完成结论；以上为交付后加固，部署验证见 `07-evidence-log.md` `E37`。
