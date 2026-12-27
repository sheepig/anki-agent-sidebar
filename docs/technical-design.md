# Anki Agent Sidebar (ACP) 总体技术方案与架构设计

## 1. 设计目标

本插件在 Anki Desktop 内提供一个常驻可停靠侧边栏，围绕五大核心能力构建：

1. **全生态多 Agent 接入**：通过标准 **Agent Client Protocol (ACP)** 接入主流本地 Agent（Claude Code、Codex、Gemini CLI、OpenCode、GitHub Copilot、Cursor Agent、Qwen Code、Kimi CLI、Kiro CLI、Goose、Mistral Vibe、Cline、Factory Droid、Pi 等），并结合官方 Registry CDN 自动发现新 Agent。
2. **复习上下文同步与按需 MCP 读卡**：自动感知切卡、翻面与评分事件，支持在模式快捷按钮中使用 `{{Field}}` 卡片变量直接展开当前卡片内容，并由 Agent 通过内嵌 MCP 工具 `get_current_card` 按需读取卡片完整字段、统计信息、复习历史 `revlog` 与媒体引用。
3. **按模型上下文估算与自动切换新对话**：根据当前会话实际使用的**模型**匹配上下文窗口大小（支持 ACP `usage_update` / `session/new` 上报及 `model_context_windows` 精确/前缀匹配），预计接近模型上下文上限时直接通过 `session/new` 开启全新普通对话。
4. **项目目录绑定（默认按卡组，可自由修改）+ 全局 `AGENTS.md`**：每个卡组默认自动绑定独立项目目录（`user_files/projects/<deck_slug>/`）作为 ACP `session/new` 的 `cwd`，支持用户按卡组（含父卡组继承）改绑到任意本地项目目录（如 Obsidian 库、笔记仓库），并支持定义全局 `AGENTS.md` 与项目级 `AGENTS.md` 分层生效。
5. **可定义做题模式与安全笔记写回**：支持内置与自定义学习/做题模式，并通过内嵌本地 Anki MCP Server 与“提案 -> Diff 预览 -> 用户点击应用（`CollectionOp` 原生 Undo）”机制安全修改卡片笔记。

---

## 2. 总体架构设计图

```mermaid
flowchart TB
    subgraph AnkiHost["Anki Desktop 进程 (Qt 主线程 / PyQt6)"]
        Reviewer["Anki Reviewer / Browser"]
        Hooks["AnkiHookRegistry (aqt.gui_hooks)"]
        Context["CardContextExtractor (模板驱动卡片上下文提取)"]
        Workspace["WorkspaceResolver (卡组项目绑定 + 全局/项目 AGENTS.md)"]
        Controller["AddonController (挂于 mw)"]
        Mutations["NotePatchManager (CollectionOp / QueryOp)"]
        Collection["Anki Collection SQLite (cards / notes / revlog)"]

        subgraph DockUI["QDockWidget 侧边栏"]
            WebView["AnkiWebView (setWebExports)"]
            Frontend["Preact + TypeScript + Tailwind UI (Chat / Quiz Card / Diff Card / Rollover 提示)"]
        end
    end

    subgraph AsyncLayer["后台 asyncio 守护线程"]
        ClientMgr["ACP Session & Client Manager"]
        Rollover["SessionContextTracker (Token 估算与自动切会话)"]
        PermBroker["Permission Broker (最小权限 + 绑定项目作用域)"]
        RegSync["ACP Registry Sync (CDN + 本地缓存)"]
        McpServer["Embedded Anki MCP Server (127.0.0.1 + Bearer Token)"]
    end

    subgraph Agents["外部本地 ACP Agent 子进程 (cwd = 当前卡组绑定项目目录)"]
        Agent1["Claude Code / Codex / Gemini CLI"]
        Agent2["OpenCode / Copilot / Cursor / Kimi / Goose / ..."]
        StdioBridge["mcp/stdio_bridge.py (仅不支持 HTTP MCP 时启用)"]
    end

    subgraph Storage["本地持久化与项目目录"]
        Config["config.json + meta.json"]
        SessionDB["user_files/sessions.sqlite3"]
        ModesDir["user_files/modes/*.json"]
        GlobalAgentsMd["全局 AGENTS.md (默认 user_files/AGENTS.md)"]
        BoundProjects["卡组绑定项目目录 (默认 user_files/projects/<deck> 或用户指定目录)"]
        RegCache["user_files/registry_cache.json"]
    end

    Reviewer -->|"show_question / show_answer / answer_card"| Hooks
    Hooks --> Context
    Context --> Controller
    Workspace --> Controller
    GlobalAgentsMd --> Workspace
    BoundProjects --> Workspace
    Controller <-->|"pycmd / webview.eval"| WebView
    WebView --- Frontend
    Controller <-->|"run_coroutine_threadsafe / run_on_main"| ClientMgr
    ClientMgr --- Rollover
    Controller --> Mutations
    Mutations <--> Collection
    Controller <--> Config
    Controller <--> SessionDB
    Controller <--> ModesDir
    RegSync <--> RegCache
    RegSync --> Controller

    ClientMgr <-->|"stdio JSON-RPC 2.0"| Agent1
    ClientMgr <-->|"stdio JSON-RPC 2.0"| Agent2
    ClientMgr --- PermBroker
    Agent1 -->|"Streamable HTTP MCP"| McpServer
    Agent2 -->|"stdio MCP"| StdioBridge
    StdioBridge -->|"Local HTTP"| McpServer
    McpServer -->|"全量/受控卡片读取 & 写回提案"| Controller
```

---

## 3. 核心交互时序：项目绑定 + 上下文自动切会话 + MCP 安全写回

```mermaid
sequenceDiagram
    actor User as 学习者
    participant UI as Sidebar WebView
    participant Ctrl as AddonController
    participant WS as WorkspaceResolver
    participant Roll as SessionContextTracker
    participant ACP as AcpClient (asyncio)
    participant Agent as 外部 ACP Agent 子进程
    participant MCP as Embedded Anki MCP Server
    participant Anki as Anki CollectionOp

    User->>UI: 发送问题或点击模式快捷指令
    UI->>Ctrl: pycmd("sidebar:{action:send_prompt}")
    Ctrl->>WS: resolve_workspace_for_deck(card.deckName)
    WS-->>Ctrl: project_dir + Global AGENTS.md + Project AGENTS.md

    Ctrl->>Roll: should_rollover(next_prompt)?
    alt 预计上下文 >= 当前模型窗口 * threshold_ratio (如 80%)
        Roll-->>Ctrl: true
        Ctrl->>ACP: session/new (cwd = project_dir, mcpServers)
        ACP->>Agent: JSON-RPC session/new
        Ctrl-->>UI: 推送 session_rolled_over 提示
    end

    Ctrl->>ACP: session/prompt (AGENTS.md + 模式 + 卡片数据)
    ACP->>Agent: JSON-RPC session/prompt

    Agent->>MCP: tools/call get_current_card / search_notes
    MCP->>Ctrl: 请求卡片全量或受控上下文 (QueryOp)
    Ctrl-->>MCP: 返回字段 / HTML / revlog / 媒体引用
    MCP-->>Agent: Tool Result

    loop 流式响应
        Agent-->>ACP: session/update (agent_message_chunk)
        ACP-->>UI: webview.eval 增量渲染
    end

    Agent->>MCP: tools/call propose_note_patch
    MCP->>Ctrl: 生成 NotePatchProposal (计算 Unified Diff)
    Ctrl-->>UI: 展示 Diff 预览卡片
    MCP-->>Agent: 返回 proposalId (pending_user_approval)

    Agent-->>ACP: response session/prompt (含可选 usage.totalTokens)
    ACP->>Roll: record_reported_usage / record_turn
    ACP-->>UI: turn_done

    User->>UI: 审阅 Diff 后点击 Apply
    UI->>Ctrl: pycmd("sidebar:{action:apply_patch, proposalId}")
    Ctrl->>Anki: CollectionOp update_note (支持原生 Undo)
    Anki-->>Ctrl: 更新成功 + reviewer.refresh_if_needed()
    Ctrl-->>UI: 状态更新为 Applied
```

---

## 4. 新增核心配置项详细设计

### 4.1 按模型上下文估算与自动切换新对话（`session_rollover`）

不同 Agent 可动态切换不同底层模型（例如同一 Agent 下分别使用 Claude 200K、GPT-5 272K、Gemini 1M 或 DeepSeek 128K），因此上下文窗口上限按**当前模型**判定，接近上限时直接开启全新普通会话。

```mermaid
flowchart LR
    Model["识别当前模型 (session/new 或 config/model_update)"] --> Window["确定模型上下文窗口 (usage_update.size 优先 -> model_context_windows 精确/最长前缀匹配 -> 默认值)"]
    TurnEnd["每轮对话结束 / 新 Prompt 发送前"] --> Usage{"Agent 是否上报 usage?"}
    Usage -->|"是"| Exact["更新 reported_used_tokens"]
    Usage -->|"否"| Est["本地中英文混合 Token 估算累加"]
    Window --> Check{"projected_tokens >= model_window * threshold_ratio ?"}
    Exact --> Check
    Est --> Check
    Check -->|"否"| Keep["继续复用当前 ACP sessionId"]
    Check -->|"是"| NewSess["重置计数并调用 session/new 开启全新普通对话"]
    NewSess --> Inject["按新会话常规流程加载 AGENTS.md 与当前卡片"]
    Inject --> Notify["侧边栏显示已切换新对话提示"]
```

配置结构（`config.json -> session_rollover`）：

```json
{
  "session_rollover": {
    "enabled": true,
    "default_context_window_tokens": 128000,
    "rollover_threshold_ratio": 0.8,
    "model_context_windows": {
      "claude-": 200000,
      "gpt-5": 272000,
      "gpt-4.1": 1000000,
      "o3": 200000,
      "o4-mini": 200000,
      "gemini-": 1000000,
      "deepseek-": 128000,
      "qwen": 256000,
      "kimi-": 256000
    }
  }
}
```

- **模型窗口判定优先级**：
  1. ACP `usage_update` / `prompt` 响应直接上报的上下文窗口大小（`size` / `contextWindow`）；
  2. `model_context_windows` 精确匹配（自动兼容带提供商前缀的名称如 `anthropic/claude-sonnet-4-5`）；
  3. `model_context_windows` 最长前缀匹配（例如针对 1M 变体配置更长前缀即可覆盖通用前缀）；
  4. 未命中时回退到 `default_context_window_tokens`。
- **Token 占用估算**：优先取 `max(agent_reported_tokens, local_estimated_tokens)`；本地估算区分 CJK（约 1.4 字符/token）与 ASCII/代码（约 4 字符/token）。
- **正常切会话**：达到阈值后直接重置计数并调用 `session/new` 开启干净的新对话，新对话按首次会话的常规逻辑加载 `AGENTS.md` 与当前卡片上下文。

### 4.2 卡片上下文与快捷按钮变量

- **发送内容所见即所得**：每轮发送给 Agent 的消息仅包含用户输入（或点击快捷按钮展开后的消息），不在背后额外拼接隐式模板内容。
- **快捷按钮 `{{Field}}` 变量**：支持在 `quick_actions[].prompt` 中使用 `{{FieldName}}` 以及内置变量 `{{FrontSide}}`、`{{BackSide}}`、`{{Deck}}`、`{{Tags}}`、`{{NoteType}}`，点击时自动按当前复习卡片展开为纯文本发送。
- **按需 MCP 读取**：当 Agent 需要完整字段、调度统计、最近 `revlog` 复习历史或媒体引用时，通过内嵌 MCP 工具 `get_current_card` 按需获取。

### 4.3 项目绑定（默认按卡组，可修改）与全局 `AGENTS.md`（`workspace_binding`）

ACP Agent 天生面向项目目录（`cwd`）工作。将 Anki 卡组与本地项目目录绑定，既能让不同学科/牌组拥有独立的学习笔记上下文、技能和规则，也能直接对接用户现有的 Obsidian 库、笔记仓或代码仓。

```mermaid
flowchart TB
    Deck["当前卡片所属卡组 (如 Japanese::Core2k::Unit1)"] --> Strategy{"binding_strategy"}
    Strategy -->|"single_project"| Single["使用 default_projects_root 单一项目"]
    Strategy -->|"per_deck (默认)"| Exact{"deck_bindings 命中当前卡组?"}
    Exact -->|"是"| ExplicitDir["使用用户自定义项目目录 (explicit_binding)"]
    Exact -->|"否"| Parent{"inherit_parent_deck_binding 且父卡组命中?"}
    Parent -->|"是"| InheritDir["继承父卡组绑定目录 (inherited_binding)"]
    Parent -->|"否"| AutoDir["自动绑定 user_files/projects/<deck_slug>/ (deck_default)"]

    ExplicitDir --> AgentsLayer["指令分层加载"]
    InheritDir --> AgentsLayer
    AutoDir --> AgentsLayer
    Single --> AgentsLayer

    GlobalMd["全局 AGENTS.md (默认 user_files/AGENTS.md 或自定义路径)"] --> AgentsLayer
    ProjMd["项目级 <project_dir>/AGENTS.md (若存在)"] --> AgentsLayer
    AgentsLayer --> AcpCwd["作为 ACP session/new 的 cwd 并注入首轮会话规则"]
```

配置结构（`config.json -> workspace_binding`）：

```json
{
  "workspace_binding": {
    "binding_strategy": "per_deck",
    "default_projects_root": "",
    "inherit_parent_deck_binding": true,
    "auto_create_deck_dir": true,
    "deck_bindings": {
      "CS::Algorithms": "/Users/sheep/notes/algo-study",
      "Japanese": "/Users/sheep/notes/japanese-vault"
    },
    "global_agents_md_path": "",
    "load_project_agents_md": true
  }
}
```

关键行为约定：
1. **默认卡组维度绑定**：未配置 `deck_bindings` 时，卡组 `Japanese::Core 2k` 自动映射到 `user_files/projects/Japanese__Core_2k/`（按需自动建目录，插件升级时保留）。
2. **用户自由修改与父卡组继承**：在 `deck_bindings`（及后续侧边栏“绑定项目目录”选择器）中修改某卡组的绑定路径后，该卡组及其子卡组（开启 `inherit_parent_deck_binding`）即切换至对应目录作为 `cwd`；复习过程中跨卡组且绑定的项目目录变化时，自动重启/切换至目标目录的 ACP 会话。
3. **全局 `AGENTS.md` + 项目级 `AGENTS.md` 分层**：
   - 全局规则默认读取 `user_files/AGENTS.md`（支持在 `global_agents_md_path` 指向外部任意路径，如 `~/.anki-agent/AGENTS.md`）；
   - 若绑定项目目录中存在 `AGENTS.md` 且 `load_project_agents_md = true`，则与全局规则按 **`Global AGENTS.md` -> `Project AGENTS.md` -> `StudyMode`** 顺序合并注入新会话首轮上下文，同时绝不修改用户外部仓库中已有的 `AGENTS.md` 文件。

---

## 5. 复习上下文同步状态机

```mermaid
stateDiagram-v2
    [*] --> Idle: 打开 Anki / 离开复习界面

    Idle --> QuestionPhase: reviewer_did_show_question
    QuestionPhase --> QuestionPhase: 切换卡片 (未翻面)
    QuestionPhase --> AnswerPhase: reviewer_did_show_answer

    AnswerPhase --> Rated: reviewer_did_answer_card (ease 1..4)
    Rated --> QuestionPhase: 自动进入下一张卡片
    Rated --> Idle: reviewer_will_end

    QuestionPhase: 更新 phase=question 并同步卡片变量与 MCP 快照
    AnswerPhase: 更新 phase=answer 并同步卡片变量与 MCP 快照
```

---

## 6. 可定义学习/做题模式设计

内置 6 种模式，并支持在 `user_files/modes/<mode_id>.json` 或 `config.json -> custom_modes` 中自由扩展：

| Mode ID | 名称 | 输出形态 (`output_format`) | 核心玩法 |
| :--- | :--- | :--- | :--- |
| `tutor` | 伴学答疑 | `markdown` | 渐进式引导、概念拆解与易混点对比 |
| `quiz_mcq` | 变式选择题 | `quiz_card` | 生成交互式变式选择题并自动判分解析 |
| `quiz_cloze_rewrite` | 场景改写填空 | `quiz_card` | 新语境填空/改写，支持生成新 Cloze 卡提案 |
| `quiz_feynman` | 费曼输出自测 | `markdown` | 复述诊断盲区并建议 Anki 评分 |
| `note_enrich` | 笔记补充与重构 | `note_patch` | 补充助记/例句/标签/拆卡，Diff 确认后写入 |
| `custom_free` | 自由全量模式 | `freeform` | 通过 MCP 工具自由读写卡片数据与项目笔记，完全遵循自定义规则与 `AGENTS.md` |

自定义模式 JSON Schema（`user_files/modes/my_mode.json`）：

```json
{
  "id": "deep_error_audit",
  "name": "全量错题深度诊断",
  "description": "结合复习历史 revlog、所有字段和项目笔记分析遗忘根因并重构卡片",
  "output_format": "freeform",
  "allowed_tools": ["get_current_card", "search_notes", "propose_note_patch", "propose_new_card"],
  "quick_actions": [
    {"label": "分析遗忘规律", "prompt": "分析 {{Front}} 这张卡的 revlog 遗忘规律"},
    {"label": "重构卡片字段", "prompt": "根据我的项目规则重构当前卡片"}
  ]
}
```

---

## 7. 安全模型与权限网关（Permission Broker）

| 权限类别 | 默认策略 | 说明 |
| :--- | :--- | :--- |
| `permissions.allow_project_fs_read` | `true` | 允许 Agent 读取当前卡组绑定项目目录内的学习笔记与 `AGENTS.md` |
| `permissions.allow_project_fs_write` | `false` | 可由用户按需开启，仅限于绑定项目目录内写入学习总结/草稿 |
| `permissions.allow_fs_read` / `allow_fs_write` | `false` | 默认禁止读写绑定项目目录之外的宿主机文件 |
| `permissions.allow_terminal` | `false` | 默认禁止执行任意 Shell 命令 |
| Anki MCP 只读工具（`get_current_card`、`search_notes`） | 自动放行（按当前模板数据范围返回） | 支持返回当前模板所需的卡片字段、统计与 `revlog` |
| Anki MCP 写提案工具（`propose_note_patch`、`propose_new_card`、`add_tags`） | 两阶段提案 | 工具本身不写库；必须经侧边栏 Diff 预览后点击 Apply 走 `CollectionOp` |
| 本地 MCP HTTP 服务 | `127.0.0.1` + 随机端口 + 会话级 Bearer Token | 隔离本地进程未授权访问 |

---

## 8. 持久化数据结构（`user_files/sessions.sqlite3`）

```sql
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    model_id TEXT,
    acp_session_id TEXT,
    project_dir TEXT NOT NULL,         -- 当前会话绑定的项目目录 (cwd)
    scope_type TEXT NOT NULL,          -- 'per_deck' | 'per_card' | 'global'
    scope_key TEXT NOT NULL,           -- deck_name / str(card_id) / 'global'
    mode_id TEXT NOT NULL,
    estimated_tokens INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active', -- 'active' | 'rolled_over' | 'closed'
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    card_id INTEGER,
    role TEXT NOT NULL,                -- 'user' | 'assistant' | 'tool' | 'system'
    content_json TEXT NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS patch_audit (
    proposal_id TEXT PRIMARY KEY,
    note_id INTEGER NOT NULL,
    session_id TEXT,
    reason TEXT NOT NULL,
    patch_json TEXT NOT NULL,
    status TEXT NOT NULL,              -- 'pending' | 'applied' | 'rejected'
    created_at INTEGER NOT NULL,
    applied_at INTEGER
);
```

---

## 9. 分阶段实施路线图

| 阶段 | 目标与交付物 | 验收标准 |
| :--- | :--- | :--- |
| **M0（已完成）** | 项目规范、调研、Anki 开发/调试规范、总体方案与可运行骨架（含自动切会话估算器、全量卡片数据提取、卡组项目绑定与全局 `AGENTS.md` 加载） | `unittest` 全绿、`package_addon.py` 校验通过、可在 Anki 26.5 软链接加载 |
| **M1：ACP 对话、项目切换与自动切会话 UI 闭环** | 侧边栏增加项目绑定选择器、全局 `AGENTS.md` 快捷编辑入口、按模型计算的上下文占用进度条、后台 `registry.json` 同步与 `sessions.sqlite3` 持久化 | 实测多卡组切换自动切换绑定项目 `cwd`，长对话按当前模型窗口触发正常切新会话 |
| **M2：内嵌本地 Anki MCP Server** | 实现 `127.0.0.1` Streamable HTTP MCP Server 与 `mcp/stdio_bridge.py`，打通全量卡片查询、检索与 Diff 提案写回 | Agent 可主动查询同牌组卡片与 `revlog` 并提交 Diff，Apply 后支持 `Cmd+Z` 撤销 |
| **M3：可定义做题模式与交互题卡** | 实现 `anki-quiz` 交互选择题/填空题组件、自定义模式可视化编辑器（含卡片面、`{{field}}` 模板、统计与复习历史配置） | 支持交互判分、自由模板规则执行、热加载自定义模式 |
| **M4：打磨与发布** | 快捷键绑定、跨平台回归测试、发布版 `.ankiaddon` 与 AnkiWeb 资料 | 全平台无阻塞、无子进程残留、可离线安装 |
