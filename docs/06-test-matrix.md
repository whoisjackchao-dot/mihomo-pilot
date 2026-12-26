# 测试用例规格与追踪矩阵

## 1. 执行规则

- 命令：`python -m pytest`（`pyproject.toml` 已带 `addopts = "-q"`，再传 `-q` 会变成 `-qq` 把汇总行也吞掉；CI 见 `.github/workflows/ci.yml`）
- Windows 本地注意：工作区沙箱下默认 `%TEMP%` 不可写，`test_missing_file_raises` 会报 `PermissionError`；先设 `$env:TMP='D:\DSH\tmp'` 即可
- 环境：Python 3.12.14，pytest 9.2.0；**不需要**真实 mihomo（`tests/test_engine_contract.py` 用内置假控制器）
- 判定：全部通过才算通过；跳过=未验证；不允许用"注释掉断言"换绿
- 本文件里的用例名与 `tests/` 里的函数名逐一对应（改名必须同步）

## 2. 用例

### 2.1 候选筛选 `tests/test_candidates.py`（11 条）

| 编号 | 函数 | 覆盖需求 | 断言要点 |
| --- | --- | --- | --- |
| cand-01 | `test_selector_group_is_not_a_candidate` | R08 | 组不能当目标，否则会把订阅自己的 url-test 又接回来 |
| cand-02 | `test_builtin_targets_are_never_candidates` | R08 | `DIRECT`/`REJECT`/`PASS`/`COMPATIBLE` 永不作目标 |
| cand-03 | `test_concrete_node_is_candidate` | R08 | 具体协议节点可作目标 |
| cand-04 | `test_exclude_pattern_matches` | R08 | 黑名单命中即排除 |
| cand-05 | `test_include_pattern_is_whitelist` | R08 | 白名单非空时只留命中项 |
| cand-06 | `test_select_candidates_filters_payload` | R08 | 整包过滤，混合类型正确分流 |
| cand-07 | `test_bad_regex_raises` | R08 | 非法正则必须报 `CandidateError`，即使该名字本会被前面的类型过滤挡掉 |
| cand-08 | `test_region_key_uses_flag_prefix` | R11/E08 | 旗帜 emoji 作地区键 |
| cand-09 | `test_region_key_falls_back_to_first_token` | R11 | 无旗帜时退化到首 token |
| cand-10 | `test_shortlist_keeps_each_region_represented` | R11/E09 | 纯按延迟取前 N 会让美国节点挤掉亚洲节点 |
| cand-11 | `test_shortlist_respects_limit` | R11 | 总上限生效 |

### 2.2 配置加载 `tests/test_config.py`（12 条）

| 编号 | 函数 | 覆盖需求 | 断言要点 |
| --- | --- | --- | --- |
| cfg-01 | `test_defaults_are_safe` | R10/R07 | 缺省值可用且 `dry_run=True` |
| cfg-02 | `test_unknown_top_level_key_is_rejected` | R10 | 拼错键必须失败 |
| cfg-03 | `test_unknown_section_key_is_rejected` | R10 | 段落内的未知键同样失败 |
| cfg-04 | `test_empty_groups_is_rejected` | R10 | 托管组不能为空 |
| cfg-05 | `test_negative_margin_is_rejected` | R10 | 阈值不得为负 |
| cfg-06 | `test_string_group_becomes_tuple` | R10 | 单值写法归一成元组 |
| cfg-07 | `test_env_dry_run_can_be_disabled` | R10/R07 | 环境变量可关干跑（容器场景） |
| cfg-08 | `test_bad_port_is_rejected` | R10 | 端口越界报错 |
| cfg-09 | `test_missing_file_raises` | R10/R09 | 配置缺失给出明确异常 |
| cfg-10 | `test_group_discovery_defaults_off` | R10 | `group_discovery` 默认 `off`，显式组行为不变 |
| cfg-11 | `test_rule_group_discovery_allows_empty_groups` | R10 | `groups: []` + `group_discovery: rule` 合法 |
| cfg-12 | `test_rule_group_discovery_requires_known_mode` | R10 | 未知模式报错 |
| cfg-13 | `test_yaml_off_for_group_discovery_is_accepted` | R10 | YAML 1.1 把裸 `off` 解析成布尔 `False`，仍按 `"off"` 处理（CI 冒烟暴露） |

### 2.3 引擎与控制器契约 `tests/test_engine_contract.py`（10 条）

| 编号 | 函数 | 覆盖需求 | 断言要点 |
| --- | --- | --- | --- |
| eng-01 | `test_dry_run_pins_while_measuring_then_restores` | R03/R07 | 干跑也要临时切、测完还原 |
| eng-02 | `test_live_mode_switches_to_best_node` | R03 | 最优节点被写入并记 `applied` |
| eng-03 | `test_only_whitelisted_group_is_written` | R06 | 只写白名单组 |
| eng-04 | `test_group_entries_are_reported` | R05 | 组指向组时解析到具体节点再比较 |
| eng-05 | `test_controller_down_is_reported_not_raised` | R09 | 控制器不可达降级，不抛异常、不写入 |
| eng-06 | `test_unknown_managed_group_is_skipped` | R06 | 不存在的组记错误并继续处理其它组 |
| eng-07 | `test_every_managed_group_current_node_is_measured` | R02/R03 | 每个托管组的当前节点都进入测量队列 |
| eng-09 | `test_rule_discovery_manages_group_when_named_group_is_empty` | R10/R03 | `groups: []` + `rule`：组名由 `/rules` 发现、写入白名单包含它、`snapshot().groups` 显示发现结果 |
| eng-10 | `test_rule_discovery_failure_falls_back_to_explicit_groups` | R09/R10 | `/rules` 404 时退回显式 `groups`，本轮仍正常 |

### 2.4 策略 `tests/test_policy.py`（11 条）

| 编号 | 函数 | 覆盖需求 | 断言要点 |
| --- | --- | --- | --- |
| pol-01 | `test_no_measurement_holds` | R04 | 无测量不动作 |
| pol-02 | `test_current_unknown_holds` | R04 | 当前节点未知不动作 |
| pol-03 | `test_current_unmeasured_holds` | R04 | 当前节点未测到不动作 |
| pol-04 | `test_current_is_best_holds` | R04 | 当前最优不动作 |
| pol-05 | `test_below_margin_holds` | R04 | 改善未超 `margin_ms` 不动作 |
| pol-06 | `test_requires_confirmations_then_switches` | R04 | 连续确认才切 |
| pol-07 | `test_pending_resets_when_best_flips` | R04 | 目标翻转要重新计数，防抖动 |
| pol-08 | `test_cooldown_blocks_repeat_switch` | R04 | 冷却期内不切 |
| pol-09 | `test_hourly_cap_blocks` | R04 | 每小时次数上限 |
| pol-10 | `test_switch_clears_pending_and_records` | R04 | 切换后待定清零、计数累加 |
| pol-11 | `test_failed_node_without_samples_is_not_ranked` | R04 | 全失败节点不参与排序 |

### 2.5 指标 `tests/test_metrics.py`（4 条）

| 编号 | 函数 | 覆盖需求 | 断言要点 |
| --- | --- | --- | --- |
| met-01 | `test_escape_label` | R05 | 标签转义 |
| met-02 | `test_render_has_expected_series` | R05 | 指标名/标签/值齐全；未测到输出 `NaN` 而不是 0 |
| met-03 | `test_undisclosed_round_does_not_emit_round_metrics` | R05 | 未完成轮次不暴露半截数据 |
| met-04 | `test_every_line_is_parseable` | R05 | 每行符合 exposition 格式 |

### 2.6 面板与 HTTP `tests/test_web.py`（5 条）

| 编号 | 函数 | 覆盖需求 | 断言要点 |
| --- | --- | --- | --- |
| web-01 | `test_healthz` | R05 | 健康检查恒 200 |
| web-02 | `test_status_is_json` | R05 | 状态 JSON 可读 |
| web-03 | `test_metrics_content_type` | R05 | `text/plain` |
| web-04 | `test_panel_has_no_write_controls`（`tests/test_panel.py`） | R06 | 页面里不得出现 POST/切换入口 |
| web-05 | `test_openapi_is_disabled` | R06 | `/openapi.json` 404，不给写接口留入口 |
| web-06 | `test_panel_surfaces_restore_errors`（`tests/test_panel.py`） | R05/E23 | 还原失败必须在面板可见，不能只进日志 |

### 2.7 还原失败（`tests/test_engine_contract.py` 内，1 条）

| 编号 | 函数 | 覆盖需求 | 断言要点 |
| --- | --- | --- | --- |
| eng-08 | `test_restore_failure_is_retried_and_recorded` | R09/G9 | 还原被拒要重试（≥3 次）、写进 `Round.restore_errors`、且不能因此记一条切换历史 |

### 2.8 规则发现 `tests/test_discover.py`（6 条，2026-12-23 新增）

| 编号 | 函数 | 覆盖需求 | 断言要点 |
| --- | --- | --- | --- |
| disc-01 | `test_common_selector_of_proxied_rules_is_found` | R10 | 走代理的规则链共同经过的 Selector 即托管组（`🔰代理出口`） |
| disc-02 | `test_match_chain_is_used_when_no_common_selector_exists` | R10 | 无公共 Selector 时退回 `Match` 链最深（最后）的 Selector |
| disc-03 | `test_rules_going_direct_are_not_discovered` | R10 | 最终落到 `DIRECT` 的规则链不参与发现 |
| disc-04 | `test_empty_or_missing_rules_return_nothing` | R10 | 空规则表返回 `[]` |
| disc-05 | `test_cycle_is_broken_without_hanging` | R10 | `now` 成环不死循环、不误选 |
| disc-06 | `test_selector_pointing_directly_to_node` | R10 | Match → Selector → 节点：返回该 Selector |

合计 **67** 个测试项（`test_candidates` 11、`test_config` 13、`test_discover` 6、`test_engine_contract` 10、`test_metrics` 4、`test_panel` 2、`test_policy` 12、`test_web` 5；参数化展开后 67）。

## 3. 错误变异敏感性

| 变异 | 期望 | 实测 |
| --- | --- | --- |
| 去掉 dry-run 的还原调用 | eng-01 红 | 未逐条执行（待 M3 补） |
| 允许写非白名单组 | eng-03 红 | 未逐条执行（待 M3 补） |
| 忽略 `confirmations` | pol-06/pol-07 红 | 未逐条执行（待 M3 补） |
| 未测到输出 0 而不是 NaN | met-02 红 | 未逐条执行（待 M3 补） |
| 面板加一个 POST 跳转 | web-04 红 | 未逐条执行（待 M3 补） |

> 说明：**这一节目前是拟定项，尚未实测**。M3 里程碑要求逐条做变异并贴结果，做到之前不要当已验证。

## 4. 追踪矩阵

| 需求 | 用例 |
| --- | --- |
| R01 容器化部署 | T01（手工，见 09-acceptance.md） |
| R02 质量探测 | eng-01、eng-04、T02 |
| R03 自动切换 | eng-01、eng-02、pol-06 |
| R04 抖动/冷却/次数 | pol-01…pol-11 |
| R05 只读观测 | met-01…met-04、web-01…web-03、web-05 |
| R06 最小权限 | eng-03、eng-06、web-04、web-05 |
| R07 干跑 | eng-01、cfg-01、cfg-07 |
| R08 候选筛选 | cand-01…cand-07 |
| R09 容错 | eng-05、cfg-09 |
| R10 配置 | cfg-01…cfg-09 |
| R10/R13 规则发现托管组 | cfg-10…cfg-12、disc-01…disc-06、eng-09、eng-10 |
| R11 探测口径 | cand-08…cand-11、E10/E11 |
| R12 可交付 | CI workflow、README |

## 5. 执行记录

| 时间 | 命令 | 结果 |
| --- | --- | --- |
| 2026-12-05 08:5x | `python -m pytest` | 首轮 5 failed：`Vmess` 大小写、非法正则被类型过滤提前短路、`/openapi.json` 仍开启 → 均已修 |
| 2026-12-05 09:0x | `python -m pytest` | **50 passed**, 1 warning（第三方 anyio 弃用，与本项目无关） |
| 2026-12-05 09:23 | `python -m pytest` | **52 passed**（补地区保底与多组测量用例） |
| 2026-12-05 09:45 | `python -m pytest` | **55 passed**, 1 warning, 8.24s（新增还原重试 1 条 + 面板 2 条） |
| 2026-12-23 08:50 | `python -m pytest -o addopts= -q` | **66 passed**, 1 warning, 8.55s（新增 `test_discover.py` 6 条、配置 3 条、引擎 2 条） |
| 2026-12-23 10:45 | `python -m pytest -o addopts= -q` | **67 passed**, 1 warning, 9.69s（新增 cfg-13：YAML `off`→`False` 兼容） |

## 6. 自动化裁决者纪律

- 测试失败时不得修改断言来"通过"：先判定是代码错还是用例错，并在 `07-evidence-log.md` 留一行
- 只读真实环境的行为（E12 一类）无法自动化，必须手工执行并贴数据
