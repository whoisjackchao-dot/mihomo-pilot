# 交付清单与 DoD

> 宣称"项目完整交付"前，本文件的自检必须全绿。
> **两种"完成"分开**：文档交付完成 ≠ 产品完整交付。
> `BLOCKED`、`NOT_RUN`、只在 mock 通过、只有截图、只有源码、构建绿、测试总数好看——**均不算完整交付**。

## 0. 本次结论（先写结论，再列证据）

**本地交付：完成（可构建、可运行、已真机验收）。**
**对外宣称"全部门槛通过"：不成立** —— `G3`（抖动注入）只有模型回放证据、`B03`（重启自启）仅静态条件成立未动态验证、`B06`（24h soak）仍在采样中、`B12`（还原重试仍可能失败）。发布说明必须原样带出这四条。
**公开发布：已完成**（<https://github.com/whoisjackchao-dot/mihomo-pilot>，tag `v0.1.0`，见 §8 与 `PUBLISH.md`）。

## 1. 功能与行为

- [x] 每条需求 `R` 至少有一条通过证据（矩阵见 `06-test-matrix.md`；`R11` 的 HTTPS 口径修订见 `09-acceptance.md`）
- [ ] 全部必需用例已运行通过；无 `BLOCKED`/`NOT_RUN`（或已被用户明确豁免）→ **未满足**：`G3` 只有回放证据（`B10`：仍无真机抖动注入手段）
- [x] 核心行为在真实组合上工作：真实 mihomo v1.19.33 + 真实订阅节点 + 真实 OpenClash + 真实旁路路由（E12/E14/E15/E16）
- [x] "结果不确定"有人工处理流程：面板/`/api/status` 展示每轮决策与 `reason`，异常时保持不动并显示 `controller_down`
- [x] 明确写出**不承诺**的保证：不承诺跨容器崩溃保持策略状态（重启清零）；不承诺测量期连接零抖动（ADR-004）；不承诺单 URL 探测代表全局质量

## 2. 质量与真实性

- [x] 已批准的时延/可靠性标准通过：`G2` 收敛后 ≤1.01，`G6` 资源达标，`G7` 故障降级 8.1s
- [x] 门槛有验收记录，分母完整（`09-acceptance.md` §2 列出全部 7 轮，不只列收敛轮）
- [x] 无已知违反需求类缺陷；唯一发现的"文档与实现冲突"是 `dry_run` 语义，已按规则改文档并全链同步（`R08`、配置契约、`ADR-004`、验收表）
- [ ] 真实组合与故障注入已验证 → **部分**：控制器不可达已注入（`G7`），延迟抖动与写失败未注入
- [x] 上游文档/实测/历史实验各自标注：`03-feasibility.md` 与 `07-evidence-log.md` 每条都带级别

## 3. 交付件

| 类别 | 内容 | 状态 |
| --- | --- | --- |
| 源码 | `src/`、`tests/`、`tools/`、`Dockerfile`、`docker-compose.yml`、`config.example.yaml`（共 61 个受控文件，已推送 GitHub `main`） | ✅ |
| 锁定 | `requirements.txt` 固定版本（fastapi 0.119.1 / uvicorn 0.39.0 / httpx 0.28.1 / pyyaml / pytest 9.2.0） | ✅ |
| 许可 | `LICENSE`（MIT）+ `THIRD-PARTY.md`（22 个运行时/开发依赖的版本与许可，含 certifi MPL-2.0 与 busybox GPL-2.0 的分发提示） | ✅ |
| 产物 | 镜像 `mihomo-pilot:0.1.0`，`sha256:ba58323279cb28f7de67bc4983cab10e39b2fa538e0f1a2a47b9962f5424a64e`，69.2MB，`linux/amd64` | ✅ |
| 文档 | 安装/配置/运维/已知限制（`README.md`）+ dayu 全文档集（`docs/`） | ✅ |
| 证据 | 55 条测试、`E01`–`E26` 分层证据、验收记录、资源实测、遗留限制 | ✅ |

缺失项（不隐藏）：升级/回退流程只写了文档、未做真实 v0.1.1 场景演练。

## 4. manifest

```json
{
  "name": "mihomo-pilot",
  "version": "0.1.0",
  "built_at": "2026-12-05T09:08:06+08:00",
  "source_hash": "b4baad0",
  "artifacts": [
    {"path": "image:mihomo-pilot:0.1.0", "sha256": "ba58323279cb28f7de67bc4983cab10e39b2fa538e0f1a2a47b9962f5424a64e", "bytes": 72589824}
  ],
  "toolchain": {"python": "3.12.14", "pip": "26.2.1", "docker_client": "27.3.1", "docker_compose": "v2.39.1"},
  "dependencies": {
    "fastapi": "0.119.1", "uvicorn": "0.39.0", "httpx": "0.28.1", "pyyaml": "6.0.3", "pytest": "9.2.0"
  },
  "protocol_versions": {"mihomo": "v1.19.33"}
}
```

> `source_hash` 是首个提交（单提交仓库）；镜像 sha256 为构建产物 ID，非 registry digest（未推送 registry）。
> 未做逐字节可复现构建，不宣称可复现。

## 5. 操作验证

- [x] 按 `README.md` 从零走通：准备配置 → `docker compose up -d --build` → 看日志/面板 → 干跑 → 转真实切换
- [x] 不修改全局安全策略：不碰 mihomo yaml、不改防火墙、不重启 OpenClash（故障注入用的 nft 规则在验收后已删除，`iptables -S INPUT` 已复核）
- [x] 从交付源码可构建功能等价产物（容器内构建，26s）
- [x] 测试进程/监听/临时文件已清理；用户既有环境未被破坏（`/overlay` 增量 77.6MB 可 `docker compose down --rmi local` 回收）
- [x] 普通用户全流程（安装 → 配置 → 核心操作 → 状态查看 → 失败处理 → **退出/卸载**）→ 卸载与重装已演练：`docker compose down --rmi local`（容器与镜像均删除）→ `docker compose up -d --build` → 39s 内 `healthy`、首轮 `controller_ok=true`、三组仍指向 `🇭🇰 Basic-香港-BGP-SSR-02`；**重建出的镜像 ID 与首次构建完全一致**（`sha256:ba583232…`），说明构建不含不确定性来源（时间戳/随机化），但仍不宣称逐字节可复现

## 6. 脱敏检查（已执行，记录在此）

- [x] 无真实凭据：controller secret 与代理口令（两个真实值）已替换为 `<CONTROLLER_SECRET>` / `<PROXY_PASSWORD>`，涉及 `docs/00-index.md`、`docs/03-feasibility.md`、`tools/ttfb_compare.py`
- [x] 无设备标识：MAC `60:be:…` 已从文档移除
- [x] 无机场/服务商识别信息（订阅域名、到期时间、流量额度已不体现在仓库文本中）
- [x] 无用户数据/日志正文
- [ ] 网络配置：仍保留局域网私有地址 `192.168.31.138` 作为示例（RFC1918，判断为可接受；如需彻底匿名化，发布前统一替换为 `192.168.1.2`）
- [x] 历史提交已重写：原开发历史含明文 secret，已把仓库重建为单一发布提交后才推送
- [x] **2026-12-05 10:11 已轮换** controller secret 与代理口令（改 uci 后重启 OpenClash；新旧值验证见 `SECURITY.md` 与 `07-evidence-log.md` `E29`）
- [x] 自动化扫描：`tools/secret_scan.py`（工作区/全历史/远端镜像）+ `.githooks/pre-commit` + CI `secrets` job；公开镜像扫描 secret 0 命中（`E28`）
- [!] 残余：GitHub 上旧提交 `18a226b` 仍可被 API 取回（`E27`），因凭据已轮换，旧值已失效；如需清痕需联系 GitHub Support 或重建仓库
- [!] 仍需人工加固：SSH `root/root`、面板无鉴权（`Q07`）、`9090/7893/8787` 未按 LAN 段限流——详见 `SECURITY.md`「建议加固」

## 7. 遗留限制

| 限制 | 现象 | 影响范围 | 触发条件 | 规避方式 | 是否阻塞 |
| --- | --- | --- | --- | --- | --- |
| 测量期钉住 | 每轮约 10–13% 时间组被临时指向候选节点 | 新建连接可能短暂走候选 | `top_n`/`samples` 偏大、周期偏短 | 调小 `top_n`、加大 `interval_s` | 否（已文档化） |
| 单 URL 判据 | 只按一个 URL 排序 | 其他站点体验可能不同 | 探测站点与实际用途不一致 | 把 `probe.url` 配成主用站点 | 否 |
| 抖动未注入 | `G3` 部分（回放） | 真机误切率未知 | 网络抖动剧烈 | 调大 `margin_ms`/`confirmations` | 是（发布说明须写明） |
| 还原重试仍失败 | `B12` | 组会停在候选节点（面板已提示） | `PUT` 连续被拒 | 看面板横幅与 `restore_errors` | 是（同上） |
| 重启自启未动态验证 | `B03` | 静态条件已具备（`/etc/rc.d/S99dockerd`、`S50cron` 存在；容器 `RestartPolicy=unless-stopped`），但**没有真的重启过路由器** | 断电/升级 | 重启后 `docker ps` 检查 | 是（同上） |
| 无 24h 数据 | `B06` | 长稳性未知（采样器已装：`tools/soak.sh` 经 cron 每 10 分钟写 `soak.log`，首条 42.98MiB/`healthz=200`） | 长时间运行 | `tail -20 /root/mihomo-pilot/soak.log` | 否 |

## 8. 发布授权

| 项 | 状态 |
| --- | --- |
| 本地完整交付 | 完成 |
| 公开发布（建仓/推送/tag） | **已完成**：推送并打 tag `v0.1.0`；**未发 GitHub Release**。历史因一次自查行泄漏凭据被重写为单个发布提交（见 `PUBLISH.md` 历史说明） |
| 发布前审查（账号、归属、脱敏、署名） | 脱敏已做；账号/仓库名/署名为待确认 |

> 发布是**独立授权项**。已明确"先本地交付、验收后再决定"时，**不要提前推送**。

## 9. 交付后增量（2026-12-23）

- 上表中"55 条测试 / `E01`–`E26`"等旧数字已被后续证据覆盖：现为 **66 passed**、`E01`–`E37`（详见 `07-evidence-log.md`；`G3`/`G9` 已有真机注入，`B03` 已重启验证，`B06` 已完成 10.6 天 soak）。
- 订阅改名事故（`E34`）后补：`group_discovery: rule` 自动发现托管组（`ADR-005`、`R13`）、soak `status=` 字段。
- 最新代码在 `main`；部署以 `.138:/root/mihomo-pilot` 的实际状态为准（本轮部署的记录见 `E37`）。
