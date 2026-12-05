# M1 契约冻结：配置契约

> 冻结日期：2026-12-05｜状态：已冻结（v0.1.0 起生效）｜关联：`R01`、`R08`–`R12`、M1
> 变更规则：任何破坏性变更必须先改本文件 + `01-decisions.md`，并在 `07-evidence-log.md` 记一条。

## 1. 加载顺序

1. `--config <path>` → 2. 环境变量 `MIHOMO_PILOT_CONFIG` → 3. `./config.yaml`

环境变量覆盖只对**单个字段**生效：`MIHOMO_PILOT_SECRET`、`MIHOMO_PILOT_DRY_RUN`。其余字段只能写文件（避免"环境变量里藏着看不见的策略"）。

## 2. 顶层键（未知键必须启动失败）

| 键 | 类型 | 默认 | 语义 | 违反时 |
| --- | --- | --- | --- | --- |
| `controller.url` | str | `http://127.0.0.1:9090` | mihomo external-controller 基址 | 不可达 → 轮次降级，不退出 |
| `controller.secret` | str | `""` | 对应 yaml 的 `secret:`；非空时按 `Authorization: Bearer` 发送 | 错 → 每轮报 401 |
| `controller.timeout_s` | float | 5 | 单请求超时（秒，>0） | ≤0 → 配置错误 |
| `proxy.url` | str | `http://127.0.0.1:7893` | 端到端探测的出口 | 不可达 → 该节点记失败 |
| `proxy.username`/`password` | str | `""` | Basic 认证；yaml 有 `authentication:` 时**必须**填 | 缺 → 407，轮次全失败并明确报错 |
| `groups` | list[str] | `[Google, YouTube, 全球代理]` | **写白名单**，只对这些组写 | 空 → 配置错误 |
| `candidates.include` | list[regex] | `[]` | 白名单正则，空=全收 | 非法正则 → 配置错误 |
| `candidates.exclude` | list[regex] | 内置 4 项 + 假节点 4 项 | 黑名单正则 | 非法正则 → 配置错误 |
| `policy.margin_ms` | float | 40 | 最小改进幅度（毫秒，≥0） | <0 → 配置错误 |
| `policy.confirmations` | int | 2 | 连续确认轮数（≥1） | <1 → 配置错误 |
| `policy.cooldown_s` | float | 300 | 同组两次切换最小间隔 | — |
| `policy.max_switch_per_hour` | int | 6 | 每小时切换上限（≥1） | <1 → 配置错误 |
| `probe.url` | str | `https://www.google.com/generate_204` | 必须是 http(s)；**生产必须 https**（ADR-002） | 非 http(s) → 配置错误 |
| `probe.samples` | int | 3 | 每节点采样次数（≥1），取中位数 | <1 → 配置错误 |
| `probe.timeout_s` | float | 5 | 单次探测超时 | ≤0 → 配置错误 |
| `probe.top_n` | int | 10 | 初筛进复测的节点总数上限 | <1 → 配置错误 |
| `probe.per_region` | int | 2 | 每个地区保底个数 | <1 → 配置错误 |
| `probe.max_concurrency` | int | 6 | API 延迟扫描并发（≥1） | <1 → 配置错误 |
| `server.host` / `server.port` | str/int | `0.0.0.0` / 8787 | 面板监听；host 网络下直接占宿主端口 | 端口越界 → 配置错误 |
| `interval_s` | float | 60 | 评估周期（≥15） | <15 → 配置错误 |
| `dry_run` | bool | **true** | true=不写组的**策略目标**，只把决策记为 `dry_run`；测量钉住/还原仍执行（ADR-004） | — |
| `log_level` | str | INFO | DEBUG/INFO/WARNING/ERROR | 非法 → 回退 INFO |

## 3. 默认排除清单（内置）

`DIRECT`、`REJECT`、`PASS`、`COMPATIBLE`，以及机场常见假节点 `^Expire:`、`^Sync:`、`^Traffic:`、`官网`。

理由：这些条目在 `/proxies` 里以"节点"身份出现，但切过去等于断网（`E13`）。

## 4. 明确不做的事

- 不读 OpenClash 的 yaml 路径、不读订阅链接、不解析 mihomo 配置文件
- 不支持多实例/多控制器（一个进程只管一个 controller）
- 不持久化策略状态（重启后冷却与计数清零，最多多切一次）

## 5. 契约测试

`tests/test_config.py`（9 条）全部对应本文件；新增键必须同时改这里与测试。
