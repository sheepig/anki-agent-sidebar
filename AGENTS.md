# AGENTS.md — Anki Agent Sidder (ACP)

本文件为本仓库（`anki-agent-sidder-addon`）的项目级工程规范与 Agent 协作指南。

## 1. 项目目标

构建一个面向 Anki Desktop（Anki 24.06+ / 25.x / 26.x，PyQt6）的侧边栏插件，通过 **Agent Client Protocol (ACP)** 统一接入市面上主流的本地 CLI/IDE Agent，在复习卡片时实现：

1. 卡片上下文实时同步（通过内嵌 Anki MCP 工具 `get_current_card` 按需读取卡片字段、统计信息与复习历史，并支持在模式快捷按钮中使用 `{{field}}` 卡片变量）。
2. 可定义的学习与做题模式（苏格拉底伴学、变式选择题、场景改写填空、费曼输出、笔记补充及用户自定义模式）。
3. 基于本地嵌入式 MCP 工具与二次确认 Diff 预览的安全笔记写回（原生支持 Anki Undo）。

## 2. 架构与工程铁律

### 2.1 运行时零 C 扩展依赖（Anki 插件核心约束）
- `src/anki_agent_sidder/` 下的运行时 Python 代码**只允许使用 Python 标准库**和 Anki 宿主自带模块（`aqt`、`anki`）。
- 禁止在插件运行时引入带 C/Rust 原生扩展的第三方包（如 `pydantic-core`、`cryptography`、`lxml` 等），避免在 macOS/Windows/Linux 及 Anki Python 3.9–3.13 间出现 ABI 崩溃。
- `aqt` 和 `anki` 的导入必须延迟或做安全隔离，确保核心逻辑（`acp/`、`modes/`、`anki_bridge/context.py`、`anki_bridge/mutations.py`、`mcp/`）能够在脱离 Anki GUI 的普通 Python 环境下直接通过单元测试。

### 2.2 Anki GUI 与线程规范
- 所有 Qt 组件统一从 `aqt.qt` 导入，禁止直接 `import PyQt6` 或 `import PyQt5`。
- 所有顶层窗口/Dock 必须挂在 `mw` 或持久控制器实例上，避免被 Python 立即回收（GC）。
- Anki `Collection` 读写严禁阻塞主线程：
  - 只读耗时查询用 `aqt.operations.QueryOp`；
  - 修改笔记/标签/卡片必须走 `aqt.operations.CollectionOp`（保证原生 Undo 记录），并在成功后刷新 Reviewer/Editor。
- 所有 `gui_hooks` 回调必须在 `profile_will_close` 时干净清理，不得泄漏后台子进程或事件循环线程。
- Web 资源必须通过 `mw.addonManager.setWebExports(__name__, r"web/.*")` 暴露，使用 `/_addons/<addon_pkg>/web/...` 加载。

### 2.3 ACP 协议与安全边界
- ACP 通信运行在独立的后台 `asyncio` 守护线程中，通过 JSON-RPC 2.0 over stdio（每行一条 JSON 消息）与 Agent 子进程交互；向 Qt UI 推送事件必须切回 Qt 主线程（`mw.taskman.run_on_main` 或 Qt Signal）。
- 权限网关（Permission Broker）必须遵循最小权限原则：
  - 默认拒绝 Agent 对非绑定目录的宿主机文件系统写入与任意终端执行（`fs.writeTextFile` / `terminal`）；卡组绑定项目目录内的读写由 `allow_project_fs_read` / `allow_project_fs_write` 独立控制。
  - 笔记修改类工具必须采用 **Proposal -> UI Diff 预览 -> 用户点击应用** 的两阶段机制，禁止静默修改用户牌组。
- 学习模式模板只配置基础信息与快捷按钮（支持 `{{field}}` 卡片变量）；每次发送的内容仅包含用户实际输入或点击快捷按钮展开后的消息，额外卡片字段与复习历史由 Agent 通过 MCP `get_current_card` 按需获取。
- 会话上下文窗口监控由 `session_rollover` 控制，按当前模型上下文窗口大小估算占用，接近上限时自动调用 `session/new` 开启全新对话。

### 2.4 用户数据与项目绑定边界
- 默认配置写在 `src/anki_agent_sidder/config.json`，配置说明写在 `config.md`；运行期修改通过 `mw.addonManager.getConfig` / `writeConfig` 读写（Anki 自动存至 `meta.json`）。
- 会话历史 SQLite、ACP Registry 缓存、用户自定义学习模式 JSON、默认卡组绑定项目目录（`user_files/projects/<deck_slug>/`）及默认全局 `user_files/AGENTS.md` 均保存在 `user_files/` 下（升级时保留）；用户可在 `workspace_binding.deck_bindings` 中将任意卡组改绑到本机已有项目目录，并通过 `workspace_binding.global_agents_md_path` 指定自定义全局 `AGENTS.md` 路径。
- 打包 `.ankiaddon` 时必须排除 `meta.json`、`user_files/`、`__pycache__/` 和测试文件。

## 3. 仓库目录地图

```text
anki-agent-sidder-addon/
├── AGENTS.md                         # 项目级 Agent 协作与工程约束（本文件）
├── README.md                         # 项目概览与本地开发速查
├── pyproject.toml                    # Python 工具链与开发依赖配置
├── docs/
│   ├── tech-stack-research.md        # 技术栈与 ACP Agent 生态调研
│   ├── anki-addon-guide.md           # Anki 插件开发规范、调试与打包手册
│   └── technical-design.md           # 总体技术方案与架构设计图
├── scripts/
│   ├── link_addon.py                 # 将插件软链接至本机 Anki addons21 目录
│   ├── package_addon.py              # 校验并构建 dist/anki_agent_sidder.ankiaddon
│   └── debug_anki.sh                 # macOS 带 QtWebEngine 远程调试启动脚本
├── frontend/                         # TypeScript + Preact + Tailwind CSS v4 侧边栏前端源码（Vite 构建）
├── src/anki_agent_sidder/            # Anki 插件本体（软链接与打包根）
│   ├── __init__.py                   # 插件入口
│   ├── addon.py                      # 插件生命周期与总控
│   ├── config.py                     # 配置读取与默认值合并
│   ├── workspace.py                  # 卡组项目目录绑定与全局/项目 AGENTS.md 加载
│   ├── manifest.json                 # Anki 插件元数据
│   ├── config.json                   # 默认配置（Agent、模式、自动切会话、全量数据、项目绑定）
│   ├── config.md                     # Anki 配置界面说明文档
│   ├── acp/                          # ACP JSON-RPC 2.0 协议、客户端、自动切会话与 Registry
│   ├── anki_bridge/                  # Anki hooks、模板驱动上下文提取与安全写回
│   ├── mcp/                          # 内嵌 Anki MCP 工具定义与本地桥接
│   ├── modes/                        # 可定义学习/做题模式 Schema 与加载器
│   ├── ui/                           # QDockWidget + AnkiWebView 侧边栏宿主
│   └── web/                          # Vite 构建后的侧边栏单包静态资源（sidebar.js / sidebar.css）
└── tests/                            # 脱离 Anki GUI 的单元测试与打包校验
```

## 4. 验证与常用命令

修改代码后必须运行以下验证并确认输出通过：

```bash
# 1. 初始化/更新本地测试与 E2E 虚拟环境（Python 3.13，含 pytest / anki / aqt）
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev,e2e]"

# 2. 运行单元测试 + 真实 Anki 后端集成测试（无 GUI，秒级完成）
.venv/bin/pytest -v -m "not e2e"

# 3. 运行真实 Anki Desktop GUI + QtWebEngine CDP 端到端测试（独立临时 Profile + 独立单实例 Key，不影响正在使用的 Anki）
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py

# 4. 校验插件配置并打包 .ankiaddon
python3.13 scripts/package_addon.py --check-only

# 5. 软链接至本机 Anki addons21（首次本地联调）
python3.13 scripts/link_addon.py --dry-run
python3.13 scripts/link_addon.py

# 6. 启动带 WebView 远程调试的 Anki（macOS）
./scripts/debug_anki.sh
```

## 5. 代码与文档约定

- Python 语法兼容 `from __future__ import annotations`，类型注解完整，单文件不超过 1000 行。
- 面向用户的提示词或学习模式默认文案不写脆弱的文本断言测试；对协议编解码、卡片上下文提取、Diff 生成、Registry 解析、打包脚本保持严格测试覆盖。
- 文档中只保留当前有效的设计与规范，废弃方案及时删除。
