# M1 契约冻结：控制器契约

> 冻结日期：2026-12-05｜状态：已冻结｜关联：`R02`、`R04`、`R06`、`eng-01`–`eng-06`
> 事实来源：mihomo v1.19.33 真机 `/proxies` 响应（`E04`）+ 假控制器测试；`D01` 为官方文档。

## 1. 只使用这 5 个端点

| 方法 | 路径 | 用途 | 失败处理 |
| --- | --- | --- | --- |
| `GET` | `/version` | 轮次前探活，面板显示版本 | 失败 → 本轮 `controller_ok=false`，不改任何组 |
| `GET` | `/proxies` | 取全部组/节点、组的 `now`、节点的 `history` | 失败 → 同上 |
| `GET` | `/proxies/{name}/delay?url=&timeout=` | API 延迟初筛 | 单节点失败 → 该节点记 `None`，不中断 |
| `PUT` | `/proxies/{name}` body `{"name": "<node>"}` | **唯一的写操作**：把组指向节点 | 失败 → 该节点记失败；已切换过的要尽力还原 |
| `GET` | `/connections` | 只读：用于人工核对"新连接走了哪个节点" | 失败 → 面板显示未知，不影响决策 |

## 2. 写入边界（硬约束）

1. 写入对象 ∈ `config.groups`；不在白名单的组**一次也不能写**（`eng-03`）。
2. 写入值必须是通过 `select_candidates()` 过滤后的**具体节点**：不能是组名、`DIRECT`、`REJECT`、`PASS`、`COMPATIBLE`（`cand-01`/`cand-02`）。
3. 组当前的 `now` 若本身是组名（如 `Google → 自动选择`），比较前必须先解析到具体节点（`eng-04`）。
4. 一轮内为测量而做的临时切换，必须在该轮结束前还原为进入时的原值（`eng-01`）——包括异常路径（`finally`）。
5. 单轮写入次数上限 = `1 + 候选数`（1 次还原 + 每个候选 1 次临时切换），不得无界重试。

## 3. 数据模型（只依赖这些字段）

- 节点：`{name, type, now?, history?}`；`type` 大小写不敏感（实测 `Vmess`/`Vless`/`Wireguard`）。
- 组：`type ∈ {Selector, URLTest, Fallback, LoadBalance, Relay}`，带 `now`。
- `/proxies/{name}/delay` 响应：`{"delay": <ms>}`；失败返回 4xx/5xx 或 `delay: 0`。

## 4. 明确不依赖的字段

`udp`、`xudp`、`alive`、`tfo`、`smux`、`provider`、`dialer-proxy`、`hidden` —— 版本间不稳定，不用作判据。

## 5. 契约测试

`tests/test_engine_contract.py`（7 条）覆盖：写白名单、还原、多组当前节点纳入测量、控制器不可达降级、未知组跳过。
