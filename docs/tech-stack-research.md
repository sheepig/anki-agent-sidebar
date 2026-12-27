# 技术栈与 ACP 生态调研

> 调研基准时间：2026-12 | 目标宿主：Anki Desktop 24.06+ / 25.07+ / 26.x（本机验证版本：Anki 26.5，PyQt6 + Python 3.13）

## 1. ACP（Agent Client Protocol）协议调研

### 1.1 协议定位与核心机制

**Agent Client Protocol (ACP)**（`agentclientprotocol.com`）是由 Zed 等生态推动的开放标准，定位类比于 **LSP（Language Server Protocol）之于编辑器与语言服务**——将宿主客户端（编辑器/桌面应用）与各类 AI Agent 解耦，使任意 ACP 客户端可以通过统一协议驱动任意 ACP Agent。

核心通信特征：
- **基础传输层**：本地最通用传输为 **JSON-RPC 2.0 over stdio**（换行分隔 JSON，宿主以子进程启动 Agent）；部分远程场景支持 HTTP/SSE。
- **生命周期与核心方法**：
  - `initialize`（Client -> Agent）：协商 `protocolVersion`、`clientCapabilities`（`fs`、`terminal`）与 `agentCapabilities`（`loadSession`、`promptCapabilities`、`mcpCapabilities`）。
  - `authenticate`（按需）：当 Agent 返回需鉴权错误码时触发认证流程；多数本地 CLI Agent 直接复用本机已登录凭证（OAuth / API Key）。
  - `session/new` / `session/load`（Client -> Agent）：创建或恢复隔离会话，并传入 `cwd` 及 **`mcpServers`** 数组，使 Agent 原生挂载客户端提供的 MCP 工具。
  - `session/prompt`（Client -> Agent）：发送多模态内容块（文本、图片等）启动一轮推理。
  - `session/update`（Agent -> Client 通知）：流式推送 `agent_message_chunk`、`agent_thought_chunk`、`tool_call`、`tool_call_update`、`plan`、`available_commands_update`、`current_mode_update` 等事件。
  - `session/request_permission`（Agent -> Client 请求）：Agent 执行敏感操作前向客户端申请授权（Allow once / Always allow / Reject）。
  - `session/cancel`（Client -> Agent 通知）：中断当前生成与工具执行。
  - `session/set_mode`（Client -> Agent）：动态切换会话运行模式。

### 1.2 官方 Agent Registry 与分发机制

ACP 维护了官方公开注册表（`agentclientprotocol/registry`），通过 CDN 实时发布机器可读索引：
- 官方主索引：`https://cdn.agentclientprotocol.com/registry/v1/latest/registry.json`

每个 Agent 条目遵循 `agent.schema.json`，声明三种标准分发方式（`distribution`）：
1. **`npx`**：Node.js / npm 生态 Agent，客户端通过 `npx -y <package>@<version>` 启动。
2. **`uvx`**：Python / PyPI 生态 Agent，通过 Astral `uvx <package>` 隔离启动。
3. **`binary`**：Go / Rust / 原生二进制，按平台键（`darwin-aarch64`、`darwin-x86_64`、`linux-x86_64`、`linux-aarch64`、`windows-x86_64`）提供下载归档 URL、可选 `sha256` 及 `cmd`/`args`。

### 1.3 主流热门 ACP Agent 全景调研

下表汇总当前市面上支持 ACP（原生内置或通过官方/社区适配器）的主流 Agent，全部纳入本插件内置预设或官方 Registry 动态发现体系：

| Agent | 厂商 / 社区 | ACP 接入方式 | 典型启动命令 / 包 | 认证方式 |
| :--- | :--- | :--- | :--- | :--- |
| **Claude Code** | Anthropic / ACP 官方适配器 | 官方 npm 适配器 | `npx -y @agentclientprotocol/claude-agent-acp` | Claude 订阅登录 / `ANTHROPIC_API_KEY` |
| **OpenAI Codex** | OpenAI / ACP 官方适配器 | 官方 npm 适配器 | `npx -y @agentclientprotocol/codex-acp` | ChatGPT Plus/Pro 登录 / `OPENAI_API_KEY` |
| **Gemini CLI** | Google | 原生 `--acp` | `npx -y @google/gemini-cli --acp` 或 `gemini --acp` | Google OAuth / `GEMINI_API_KEY` |
| **Antigravity (`agy`)** | Google | 原生 `acp` 子命令 | `agy acp` | Google OAuth（`agy acp --login`）/ `GEMINI_API_KEY` |
| **DeepSeek Harness (`dsh`)** | DeepSeek AI | 原生 `--profile acp` | `dsh --profile acp`（`@deepseek-ai/dsh`） | `DEEPSEEK_API_KEY` / `dsh web` (`$DSH_HOME`) |
| **OpenCode** | OpenCode 社区 | 原生 `acp` 子命令 | `opencode acp` | 多模型 Provider 配置 |
| **GitHub Copilot CLI** | GitHub | 原生 `--acp` | `copilot --acp --stdio` | GitHub Copilot 订阅 |
| **Cursor Agent** | Cursor | 原生 `acp` 子命令 | `cursor-agent acp` | Cursor 账号登录 |
| **Qwen Code** | Alibaba Qwen | 官方 Registry / 原生 | `qwen --acp`（或 Registry 分发） | Qwen OAuth / OpenAI 兼容 Key |
| **Kimi CLI** | Moonshot AI | 原生 `acp` 子命令 | `kimi acp` | Moonshot API / CLI 登录 |
| **Kiro CLI** | AWS Kiro | 原生 `acp` 子命令 | `kiro-cli-chat acp` | AWS / Kiro 账号 |
| **Goose** | Block | 原生 `acp` 子命令 | `goose acp` | 多 Provider 配置 |
| **Mistral Vibe** | Mistral AI | 官方 Registry / 原生 | `vibe-acp` / Registry 分发 | `MISTRAL_API_KEY` |
| **Cline CLI** | Cline | Registry / 适配器 | `cline` ACP 模式 / Registry | 多模型 Provider 配置 |
| **Factory Droid** | Factory | 原生 `--output-format acp` | `droid exec --output-format acp` | Factory 账号 |
| **Pi** | 社区 | npm 适配器 | `npx -y --package=pi-acp -- pi-acp` | 多模型 Provider 配置 |
| **Amp / Auggie** | Sourcegraph / Augment | Registry / 社区适配器 | 通过 Registry 同步或自定义命令配置 | 对应 CLI 登录态 |

**设计启示**：采用 **“内置精选预设 + 官方 `registry.json` 在线同步缓存 + 用户自定义命令”** 三合一机制，既保证开箱即用，又能在新 Agent 上架官方 Registry 后无需升级插件即可发现与启用。

---

## 2. Anki Desktop 运行时与技术栈约束调研

### 2.1 运行时演变（Anki 24.x–26.x）

- **Anki 25.07 / 25.09 / 26.x（含本机实测的 Anki 26.5）**：已切换为基于 `uv` 的 Launcher 架构，运行时托管 **Python 3.13** + **PyQt6** + **QtWebEngine（Chromium）**。
- **Anki 24.06–25.02**：传统独立安装包，内置 Python 3.9 + PyQt6（及少量旧版 PyQt5）。
- **无运行时 `pip`**：Anki 插件不能要求终端用户在运行时 `pip install`，依赖必须打入 `.ankiaddon`。

### 2.2 关键技术选型决策

#### (1) ACP 客户端层：纯 Python 标准库实现 vs `agent-client-protocol` 官方 Python SDK

| 评估维度 | 官方 `agent-client-protocol` Python SDK | 自研轻量纯 Python 标准库 ACP Client |
| :--- | :--- | :--- |
| **原生扩展依赖** | 强依赖 `pydantic` v2（底层 `pydantic-core` 为 Rust 编译 `.so/.pyd`） | **零外部依赖**（仅 `asyncio`、`json`、`dataclasses`、`subprocess`） |
| **跨平台打包** | 需按 macOS arm64/x64、Windows x64、Linux x64 × Python 3.9/3.13 分别打包多套 wheel | 一份纯 Python 源码全平台、全版本通用 |
| **包体积与启动速度** | 含二进制 wheel 体积大，ABI 不匹配会直接导致 Anki 启动报错 | 体积 < 50 KB，加载耗时可忽略 |
| **协议可控性** | 封装重，需要适配不同 Agent 的细微方言差异 | 直接掌控 JSON-RPC 帧、错误恢复、权限拦截与超时控制 |

**结论**：采用 **纯 Python 标准库实现 ACP JSON-RPC 2.0 Client**，完全消除 C/Rust 扩展打包风险。开发与 CI 阶段可参考官方 ACP JSON Schema 做协议一致性校验。

#### (2) Agent 操作 Anki 的桥接机制：内嵌本地 Anki MCP Server（HTTP + stdio 通用桥）

ACP 协议在 `session/new` 时支持客户端声明 `mcpServers`。相比只靠 Prompt 文本解析（容易格式出错、无法主动检索同牌组其他卡片），通过 **内嵌本地 Anki MCP Server** 让 Agent 主动调用工具优势显著：
- **主服务**：插件在 Anki 进程内启动一个仅绑定 `127.0.0.1:<随机空闲端口>`、带每次会话随机 Bearer Token 鉴权的轻量 HTTP MCP Server（基于 Python 标准库 `asyncio`/`http`）。
- **全 Agent 兼容层**：初始化时检查 `agentCapabilities.mcpCapabilities`：
  - 若 Agent 原生支持 Streamable HTTP MCP，直接传入 `{type: "http", url, headers}`；
  - 若 Agent 仅支持 `stdio` MCP，传入插件自带的极简纯 Python 转发脚本 `mcp/stdio_bridge.py`，将 stdio JSON-RPC 转发至本地 `127.0.0.1` 端口。
- **核心收益**：所有写操作工具仅生成待确认的 `NotePatchProposal`，绝不绕过用户确认直接修改数据库。

#### (3) 侧边栏 UI 载体：`QDockWidget` + `AnkiWebView`（TypeScript + Preact + Tailwind CSS v4）

| 评估维度 | 原生 Qt Widgets (`QTextEdit` / `QListWidget`) | `QDockWidget` + `AnkiWebView`（TypeScript + Preact + Tailwind） |
| :--- | :--- | :--- |
| **Markdown / 公式 / 代码渲染** | 能力弱，富交互题卡与 Diff 视图难以实现 | 原生 Chromium 引擎，可流畅渲染流式 Markdown、公式、代码与交互题卡 |
| **交互做题卡片** | 布局笨重，样式难与 Anki 卡片一致 | 声明式组件 + shadcn 风格 Tailwind 原语，便于维护选择题、填空题与行内 Diff 卡片 |
| **主题适配** | 需手工覆盖 Qt QSS | 通过 shadcn CSS 变量映射 Anki `nightMode` / `night-mode` 自适应浅色/深色主题 |
| **开发迭代效率** | 每次改布局成本高 | Vite 单包构建（约 1 秒），配合 `QTWEBENGINE_REMOTE_DEBUGGING=8080` 可直接用 Chrome DevTools 调试 |

**结论**：采用 **`QDockWidget` 托管 `AnkiWebView`**（`default_css=False` 隔离 Anki 默认样式），前端源码位于 `frontend/`，基于 **TypeScript + Preact + Tailwind CSS v4 + shadcn 风格纯 Preact 组件（`cva` + `tailwind-merge` + `lucide-preact`）**，通过 Vite 构建为单包静态资源输出至 `src/anki_agent_sidebar/web/`（`sidebar.js` + `sidebar.css`），经由 `setWebExports` + `set_bridge_command` (`pycmd`) + `webview.eval()` 实现强类型双向通信。

#### (4) 并发与线程模型：Qt 主线程 + 独立 `asyncio` 守护线程 + `QueryOp`/`CollectionOp`

- **Qt 主线程**：负责 UI 渲染、接收 `gui_hooks`、响应 `pycmd`、向 WebView 推送流式片段。
- **独立 `asyncio` 后台线程**：运行常驻事件循环，托管所有 ACP 子进程（`asyncio.create_subprocess_exec`）、心跳/超时监控与本地 MCP HTTP Server。
- **跨线程桥接**：`asyncio` 线程通过 `mw.taskman.run_on_main(...)` 安全回调到 Qt 主线程；涉及 Anki `Collection` 读写时统一经由 `QueryOp` / `CollectionOp` 调度，彻底杜绝 UI 卡顿和 SQLite 跨线程竞争。

#### (5) 本地持久化：`user_files/` + 标准库 `sqlite3`

- **插件配置**：`config.json`（默认配置）+ Anki `meta.json`（用户覆盖）。
- **学习会话与卡片记忆**：`user_files/sessions.sqlite3`（使用 Python 内置 `sqlite3`），记录卡片/牌组对应的 ACP `sessionId`、消息归档、做题记录与已应用的笔记补丁历史。
- **Registry 缓存与自定义模式**：`user_files/registry_cache.json`、`user_files/modes/*.json`。

---

## 3. 最终技术栈总览

| 层级 | 选型 | 说明 |
| :--- | :--- | :--- |
| **语言与运行时** | Python 3.13（兼容 3.11+ / 3.9+ `annotations`） | 匹配 Anki 25.07+ / 26.x 内置环境，运行时零第三方 C 扩展 |
| **Anki 宿主 API** | `aqt.qt`、`aqt.gui_hooks`、`aqt.webview.AnkiWebView`、`aqt.operations` | 官方标准接口，保证 PyQt6 与 Undo 安全 |
| **Agent 通信协议** | ACP（JSON-RPC 2.0 over stdio）+ 官方 Registry JSON | 统一接入 15+ 主流本地 Agent 及自定义命令 |
| **Anki 工具暴露** | 内嵌本地 MCP Server（`127.0.0.1` Streamable HTTP + `stdio_bridge.py`） | 全 Agent 兼容的卡片读取、搜索与笔记补丁提案工具 |
| **侧边栏前端** | `QDockWidget` + `AnkiWebView` + TypeScript + Preact + Tailwind CSS v4 | shadcn 风格纯 Preact 轻量组件、Vite 单包离线输出、原生适配 Anki 浅色/深色模式 |
| **持久化存储** | `user_files/sessions.sqlite3` + `config.json` | 升级不丢数据，无外部数据库依赖 |
| **测试与工程化** | `unittest`（兼容 `pytest`）、`scripts/link_addon.py`、`scripts/package_addon.py` | 脱离 Anki GUI 即可运行完整协议、上下文提取、模式与打包测试 |
