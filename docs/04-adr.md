# ADR 索引

| 编号 | 决策 | 状态 | 关联 |
| --- | --- | --- | --- |
| [ADR-001](ADR-001-host-network.md) | 容器使用 host 网络 | 已批准 2026-12-05（Q01 一并批准） | R01、B05 |
| [ADR-002](ADR-002-https-probe.md) | 探测 URL 必须是 HTTPS | 已实测（E10/E11），默认值已改 | R11、G2 |
| [ADR-003](ADR-003-region-shortlist.md) | 候选初筛按地区保底 | 已实测（E08/E09） | R11、G2 |
| [ADR-004](ADR-004-pin-measure.md) | 用"钉住组 + 完整 TLS 采样"测端到端，不用 `/delay` | 已实测（E12、delay 端点失真） | R02、R04 |
| [ADR-005](ADR-005-rule-group-discovery.md) | 按 `/rules` 自动发现托管组（`group_discovery: rule`） | 已实测（E36） | R04、R13 |
