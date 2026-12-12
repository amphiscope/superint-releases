# SuperInt

> **SuperInt from amphiscope** — 跨平台 AI Agent 桌面伴随与本地用量分析工具（macOS / Windows / Linux CLI）。

[![Latest Release](https://img.shields.io/github/v/release/amphiscope/superint-releases?label=Latest%20Release)](https://github.com/amphiscope/superint-releases/releases/latest)
[![Watch Video](https://img.shields.io/badge/Demo-95s%20%E6%BC%94%E7%A4%BA%E8%A7%86%E9%A2%91-5e4ae3)](https://amphiscope.github.io/superint-releases/video.html)
[![Interactive Demo](https://img.shields.io/badge/Try%20Online-%E5%9C%A8%E7%BA%BF%E4%BA%92%E5%8A%A8%20Demo-10b981)](https://amphiscope.github.io/superint-releases/)

[![SuperInt 95 秒产品演示（1080p · 含音效）](docs/demo-cover.jpg)](https://amphiscope.github.io/superint-releases/video.html)

> ▶ [**观看 95 秒完整演示视频（1080p · 含原生与自定义音效）**](https://amphiscope.github.io/superint-releases/video.html)　｜　🖱️ [**打开在线互动 Demo（浏览器直接体验）**](https://amphiscope.github.io/superint-releases/)

---

SuperInt 面向同时使用多款 AI 编程工具的开发者与科研工作者，聚焦三项核心能力：

- **跨平台侧边交互栏与会话管理**：在 macOS 与 Windows 上均提供轻量侧边交互栏，平时克制收起、有事件或需要确认时平滑展开；集中管理 Claude Code / Desktop、Codex Desktop / CLI、Antigravity、WorkBuddy、CodeBuddy、Pi 及远端 SSH 主机的并行会话，支持原生深链跳转与官方 Hook 同步审批。
- **零代理本地用量与上下文分析**：纯本地解析磁盘日志入库（SQLite），统计用量趋势、额度预测、上下文构成、缓存失效归因与重复读/重试检测，不经代理抓包，不缓存明文对话。
- **环境体检与扩展机制**：提供本机网络连通性体检与出口 IP 质量自动化评估（自动核验归属地、ASN / 原生 ISP 属性、时区对齐等基础维度），支持脱敏诊断 JSON 一键导出，以及主题皮肤、首页表盘卡槽、自定义提示音与独立 Sidecar 插件扩展。

> 桌面客户端免费开放使用。SuperInt 采用**非网关、零转发**架构，不介入模型通信链路，详见 [隐私与技术架构说明](PRIVACY_AND_SECURITY.md)。

---

## 下载与安装

前往 [**Latest Release**](https://github.com/amphiscope/superint-releases/releases/latest) 按系统下载对应安装包：

| 平台 | 文件名格式 | 说明 |
| :--- | :--- | :--- |
| **macOS（Apple Silicon）** | `SuperInt-<版本>-mac-arm64.pkg` | macOS 15.5+，安装至 `/Applications/SuperInt.app` |
| **Windows（x64）** | `SuperInt-<版本>-windows-x64.exe` | Windows 桌面安装器 |
| **Linux（x64 CLI）** | `superint-<版本>-linux-amd64` | 适用于远端 Linux / SSH 主机的轻量命令行组件 |

- 附件中的 `.sip` 文件为客户端内置增量更新包，由应用自动校验并升级，**无需手动下载**。
- 每个版本均附带 `SHA256SUMS`，安装前可核对文件完整性：
  - macOS：`shasum -a 256 SuperInt-<版本>-mac-arm64.pkg`
  - Windows (PowerShell)：`Get-FileHash .\SuperInt-<版本>-windows-x64.exe -Algorithm SHA256`

### 首次安装系统提示处理

若首次打开安装包时遇到系统安全提示，可按以下步骤打开：

- **macOS**：右键点击 `.pkg` 安装包 → 选择「打开」；或前往「系统设置 → 隐私与安全性」底部点击「仍要打开」。
- **Windows**：在 SmartScreen 弹窗中点击「更多信息」→「仍要运行」。

> 正式系统代码签名将在后续进行。

---

## 隐私、安全与架构边界

关于本地数据读取范围、官方联网请求、**与 Magpie / CC Switch 等本地网关工具的技术路线差异**，以及插件隔离边界，详见 [**PRIVACY_AND_SECURITY.md**](PRIVACY_AND_SECURITY.md)。

---

## 反馈 Bug 与功能建议

请通过本仓库的 [**Issues**](https://github.com/amphiscope/superint-releases/issues) 提交问题或建议：

1. 点击 **New Issue**，选择「🐛 报告 Bug」或「💡 功能建议与想法」模板。
2. 建议在客户端内一键导出脱敏诊断 JSON，随现象与复现步骤一并贴入表单，便于更快定位原因。
3. **安全提醒**：提交内容与截图中切勿包含任何 API Key、代理账密、订阅链接、原始代理配置文件、SSH 私钥或激活码。

---

## 仓库说明

本仓库仅用于发布 SuperInt 安装包、签名更新清单、公开文档、在线演示与社区反馈，不含产品源码。

**SuperInt from amphiscope**
