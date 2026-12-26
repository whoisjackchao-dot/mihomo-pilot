# 安全说明（Security Policy）

本项目是一个跑在家里内网、通过 mihomo（OpenClash）控制接口做节点调度的工具。
它的威胁模型很简单：**控制接口和代理端口只应被内网访问**，所以"凭据"指的就是
mihomo 的 controller secret 与 mixed-port 的 Basic 口令。

## 报告问题

发现漏洞或凭据泄露，请**不要**开公开 issue，直接邮件联系仓库维护者
（邮箱见 `git log` 的作者信息），说明复现步骤与影响面。

## 威胁模型与边界

| 组件 | 默认监听 | 谁能访问 | 需要什么凭据 |
| --- | --- | --- | --- |
| 面板 / API（本程序） | `0.0.0.0:8787` | 内网 | 无（只读） |
| mihomo controller | `0.0.0.0:9090` | 内网 | `controller.secret` |
| mixed-port | `0.0.0.0:7893` | 内网 | `proxy.username/password` |

前提假设：路由器 NAT 没有把这三个端口转发到公网；内网设备可信。

## 2026-12-05 事件与处置

### 发生了什么

开发过程中，`PUBLISH.md` 的"推送前自查"段落把**真实**的 controller secret 与代理
Basic 口令当作 `findstr` 的搜索关键字写了进去，随后推送到公开仓库。也就是说：
本来用来防泄露的自查清单，本身成了泄露源。

### 暴露范围

- 窗口：首次推送（提交 `18a226b`）到强制重写历史（`b4baad0`）之间约 40 分钟；
  但 GitHub 不会立即回收不可达对象。
- 事实核查（2026-12-05 10:09，重写之后做的）：
  - `GET /repos/whoisjackchao-dot/mihomo-pilot/commits/18a226bbf88a...` → **HTTP 200**，
    仍可取回；其中 `PUBLISH.md` 两行明文包含两个凭据值；
  - 更早的 `859024b`、`af08ca8`、`ecaed9b`、`8ba1caa` → HTTP 422，不可访问。
- 影响：能访问 `192.168.31.138` 的内网/VPN 用户，在窗口期内拿到这两个值即可控制
  mihomo（切组、改节点）与使用代理出口。

### 处置（已完成）

1. **历史重写**：把发布历史压成单个发布提交 `b4baad0`（`v0.1.0`），再补一个文档提交
   `be959df`；强推后，全新克隆只看得到 3 个提交，`git log --all -p` 与远端镜像扫描
   对两个值均 0 命中。
2. **凭据轮换**（10:11）：这两个值由 OpenClash 的 uci 配置生成
   （`openclash.config.dashboard_password`、`openclash.@authentication[0].password`），
   直接改 yaml 会在重启时被重新生成覆盖——**这是第一次尝试失败的原因**。改为改 uci、
   重启 OpenClash 后验证：

   | 探测 | 新值 | 旧值 |
   | --- | --- | --- |
   | `GET :9090/version` | 200 | 401 |
   | `GET :9090/version`（无凭据） | 401 | — |
   | `PROXY :7893 → gstatic` | 204 | 403 |

3. **应用侧同步**：`/root/mihomo-pilot/config.yaml` 的 `controller.secret` 与
   `proxy.password` 改为新值，容器重建后 `state=ok`、三组正常调度、经网关访问
   Google 返回 204（231ms）。

### 残余风险

- GitHub 侧可能仍有不可达对象缓存。建议（未执行，需维护者操作）：
  联系 GitHub Support 请求清理该仓库的 unreachable objects，或删除重建仓库
  （会丢 stars/issues）。因为凭据已轮换，旧值的价值已降为零，这一步属于"清痕"。
- 仓库里保留了内网地址 `192.168.31.138` 作为部署示例，它不是机密，但如果
  连内网拓扑都不想暴露，可替换为占位地址（`SECURITY.md` 与本文件示例均如此约定）。

## 预防措施（已在仓库里）

- `tools/secret_scan.py`：三档规则（secret / private / placeholder），支持工作区、全部
  Git 历史、远端镜像三种扫描；已泄露值放在**未入库**的 `.secret-blocklist`（`.gitignore` 已覆盖）；
  输出一律掩码，报告本身不含明文。
- `.githooks/pre-commit`：提交前扫描已跟踪文件，命中 `secret` 直接拦下
  （启用：`git config core.hooksPath .githooks`）。
- CI `.github/workflows/ci.yml` 的 `secrets` job：`fetch-depth: 0` 扫全历史。
- `PUBLISH.md` 的发布自查改成"从本地 `config.yaml` 读真实值再比对"，不再把值写进文档。

## 2026-12-26 安全审计

完整报告：[`docs/11-security-audit-2026-12-26.md`](docs/11-security-audit-2026-12-26.md)。要点：

- 凭据 / 订阅信息：`secret_scan` 工作区 + 全历史 **0 命中**；没有订阅 URL、节点地址、UUID。
  但文档与测试曾引用真实订阅的**节点显示名**，已全部换成通用占位名（如 `🇭🇰 香港节点-A`）。
- 依赖：`pip-audit` 发现 `starlette 0.48.0` 有 12 条已知公告（被 `fastapi<0.120` 的旧区间锁住），
  已升级为 `fastapi 0.168.5` / `starlette 1.11.2`，audit **0**，67 测试通过；CI 新增 `audit` job。
- CI 已收紧：顶层 `permissions: contents: read`、Actions 固定到 commit SHA。
- 容器已收紧：`cap_drop: ALL` + `no-new-privileges`。
- 仍未做（见报告 §5）：面板鉴权（Q07）、SSH `root/root` 改强口令/密钥、防火墙限 LAN、
  controller 路径 URL encode。

## 建议加固（未做，取决于使用者的接受度）

1. 路由器 SSH 当前是 `root/root`，建议改成强口令 + 仅密钥登录，或至少限制来源网段。
2. 面板（`8787`）目前无鉴权（见 `docs/01-decisions.md` 的 `Q07`）；如需公网/多用户可达，应先加
   基础认证或只绑 `127.0.0.1`。
3. 用防火墙把 `9090`/`7893`/`8787` 限制在 LAN 网段，避免误暴露到 WAN。
4. 定期轮换 `dashboard_password` 与代理口令（同样是 uci 两个键 + 重启 OpenClash）。

## 接受的风险

- 文档/配置示例中出现 RFC1918 地址（如 `192.168.31.138`）与占位符（`<PROXY_PASSWORD>`）。
- 提交作者邮箱与时间戳按 Git 常规公开。
