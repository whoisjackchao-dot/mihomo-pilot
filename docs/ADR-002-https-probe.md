# ADR-002：探测 URL 必须是 HTTPS

> 日期：2026-12-05｜状态：已实测（无需另行批准：默认值可逆、且不扩大任何权限）｜关联：`R11`、`G2`、`E10`、`E11`

| 字段 | 内容 | 证据等级 |
| --- | --- | --- |
| **问题** | 用什么 URL 判断"这个节点现在快不快" | — |
| **证据** | 同一节点同一时段：`http://www.gstatic.com/generate_204` = 177ms，`https://www.google.com/generate_204` = 429ms；从 .138 上 `curl -w` 拆解 TLS：google 620ms / gstatic 133ms / wikipedia 458ms / github 453ms | 实测（E10、E11） |
| **候选** | A: 明文 HTTP 204（RTT 之一）；B: HTTPS 204（完整握手）；C: 混合取最差 | — |
| **选定** | B，默认 `https://www.google.com/generate_204` | — |
| **未选定** | A：只花 1 个 RTT，判不出 TLS 慢 4 倍的节点，直接把 815ms 的节点评成 177ms；C：每节点多一倍请求，收益不明确，先留作后续可选项 | — |
| **用户批准状态** | 不需要（可逆默认值，已写入 `config.example.yaml` 与 README） | — |
| **回退条件** | 若用户主用站点不是 google（例如只刷 YouTube），应改为该站点自身的 204/首页 URL；同理若 HTTPS 端点开始限流 | — |
| **实际验证状态** | 已实测：换 URL 后排序变化与真实体验一致（切到 HK-BGP-SSR-02 后 Windows 中位 201ms） | 实测（E12） |

## 切换规则

改回明文需要重新提交证据：必须证明"明文排名与真实体验一致"。不得因为"明文更省流量"单方面改回。

## 备注

`/proxies/{node}/delay?url=<https>` 也测过，但它对同一节点给出 46ms（真实 201ms）这种失真值，故**不采用**（见 ADR-004）。
