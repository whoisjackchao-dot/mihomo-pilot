# 第三方组件与许可

本项目的直接依赖只有 4 个（`requirements.txt`），其余为它们的传递依赖。版本取自镜像内实际安装的元数据（2026-12-05，Python 3.12 / musllinux）。

## 运行时依赖（打进镜像）

| 组件 | 版本 | 许可 | 用途 |
| --- | --- | --- | --- |
| FastAPI | 0.119.1 | MIT | HTTP 框架（面板与 API） |
| Starlette | 0.48.0 | BSD-3-Clause | FastAPI 的 ASGI 基座 |
| Uvicorn | 0.39.0 | BSD-3-Clause | ASGI 服务器 |
| httpx | 0.28.1 | BSD-3-Clause | 调用 mihomo API、跑端到端探测 |
| httpcore | 1.0.9 | BSD-3-Clause | httpx 传输层 |
| h11 | 0.16.0 | MIT | HTTP/1.1 协议实现 |
| anyio | 4.16.0 | MIT | 异步后端抽象 |
| certifi | 2026.11.20 | MPL-2.0 | CA 证书包（探测 HTTPS 时校验服务端证书） |
| idna | 3.21 | BSD-3-Clause | 国际化域名 |
| click | 8.5.1 | BSD-3-Clause | uvicorn 的命令行接口 |
| pydantic | 2.14.4 | MIT | 配置校验 |
| pydantic-core | 2.50.5 | MIT | pydantic 的 Rust 内核 |
| annotated-types | 0.8.0 | MIT | pydantic 类型标注 |
| typing-extensions | 4.16.0 | PSF-2.0 | 类型标注兼容层 |
| typing-inspection | 0.4.5 | MIT | 类型检查辅助 |
| PyYAML | 6.0.4 | MIT | 读 `config.yaml` |

## 开发/测试依赖（不进镜像）

| 组件 | 版本 | 许可 |
| --- | --- | --- |
| pytest | 9.2.0 | MIT |
| pluggy | 1.7.0 | MIT |
| iniconfig | 2.3.1 | MIT |
| packaging | 26.4 | Apache-2.0 |
| Pygments | 2.21.0 | BSD-2-Clause |

## 许可注意事项

- `certifi` 是 **MPL-2.0**：以未修改的二进制形式随依赖安装，不修改其源码；如需分发修改版，须公开该文件的修改。
- 本项目自身为 MIT（见 `LICENSE`），不改变任何依赖的许可。
- 镜像内未包含任何 GPL/AGPL 组件（`docker:27-alpine` 基础镜像为 Apache-2.0；`alpine:3.20` 中的 musl 为 MIT，busybox 为 GPL-2.0 —— **busybox 通过 apk 以独立包安装，按 GPL-2.0 分发义务处理：若公开分发镜像，需同时提供其源码获取方式**）。
- 上述 GPL 义务针对镜像分发；仅在本机运行不触发分发义务。发布到 GitHub 时若附 Release 镜像，请在 Release 说明里注明基础镜像与 busybox 的来源。

> 本清单由 `pip` 元数据 + 各项目官方许可声明整理；未逐字附全文。如需合规归档，请把各包的 `LICENSE` 文本一并打包。
