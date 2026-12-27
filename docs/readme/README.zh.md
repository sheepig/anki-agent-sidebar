<div align="center">

# Anki Agent Sidebar (ACP)

**让 Anki Desktop 进化为多模态 AI 伴学搭档 — 基于 Agent Client Protocol (ACP)**

[![Anki Desktop](https://img.shields.io/badge/Anki-24.06%20%7C%2025.x%20%7C%2026.x-2563eb?style=flat-square)](https://apps.ankiweb.net/)
[![ACP Protocol](https://img.shields.io/badge/Protocol-ACP%20JSON--RPC%202.0-0f766e?style=flat-square)](https://agentclientprotocol.com/)
[![Languages](https://img.shields.io/badge/Languages-20%20种语言-7c3aed?style=flat-square)](#-多语言文档)
[![Zero Native Deps](https://img.shields.io/badge/Runtime-纯%20Python%20标准库-047857?style=flat-square)](#本地开发与测试)

<p id="-多语言文档">
  <a href="../../README.md">English</a> ·
  <b>简体中文</b> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.pt-br.md">Português (BR)</a> ·
  <a href="README.ru.md">Русский</a><br/>
  <a href="README.it.md">Italiano</a> ·
  <a href="README.pl.md">Polski</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.nl.md">Nederlands</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.uk.md">Українська</a> ·
  <a href="README.th.md">ภาษาไทย</a> ·
  <a href="README.cs.md">Čeština</a> ·
  <a href="README.ar.md">العربية</a>
</p>

<a href="../media/anki_agent_sidebar_promo_youtube.mp4">
  <img src="../media/youtube_thumbnail.png" alt="Anki Agent Sidebar 宣传视频预览" width="880" />
</a>

*点击上方观看完整 1080p 配音演示视频（[`anki_agent_sidebar_promo_youtube.mp4`](../media/anki_agent_sidebar_promo_youtube.mp4)）。*

</div>

---

## 为什么选择 Anki Agent Sidebar？

**Anki Agent Sidebar** 将可停靠的多 Agent 侧边栏直接嵌入 **Anki Desktop**，通过开放标准 **Agent Client Protocol (ACP)** 统一接入本地主流 CLI/IDE AI Agent（Claude Code、OpenAI Codex、Gemini CLI、OpenCode、GitHub Copilot CLI、Cursor Agent、Qwen Code、Kimi CLI、DeepSeek Harness、Goose 等）。

无需把卡片来回复制到浏览器，AI 伴学搭档可实时感知当前复习卡片与翻面状态，通过 **14 个内嵌 Anki MCP 工具**按需读取卡片字段与 `revlog` 复习历史，直接用 Anki 原生语音引擎播放**听力题与跟读音频**，在 ACP Agent/模型支持时接收**语音输入**，并通过**两阶段 Diff 预览 + 原生撤销（`Cmd+Z` / `Ctrl+Z`）**安全写回笔记与标签。

---

## 真实使用场景示例

### 1. 外语沉浸学习 — 日语场景图文卡（英语学习者视角）

结合真实日语图文场景卡进行语境记忆，用英语获得地道语气与语法拆解。

- **示例牌组**：`Japanese::Immersion`（京都喫茶店实景图 + 日语例句 + 读音 + 英文释义 + 笔记）
- **交互流程**：
  1. 通过 **ACP 语音输入** 朗读卡片例句 `窓際の席が空いていたら、そこに座りたいんですが。`，请 AI 检查发音并拆解 `〜ていたら` 与 `〜たいんですが` 的礼貌语气。
  2. AI 用英语拆解语境细节，同时调用 `play_audio` 附上 **`ja-JP` 日语跟读卡片**（支持 `0.8x / 1x / 1.2x` 变速播放）。
  3. AI 调用 `propose_note_patch` 生成笔记补充 Diff 预览（含 `+tags: polite_request, n3_grammar`），点击 **Apply to Card** 即可安全写入当前卡片，随时 `Cmd+Z` 撤销。

![日语沉浸学习演示](../media/screenshots/demo_japanese_immersion.png)

<details>
<summary>展开观看动态演示（日语场景沉浸学习）</summary>

![日语沉浸学习动图](../media/previews/demo_japanese.gif)

</details>

---

### 2. 英语单词刷题 — AI 实时出听力题与语法题（中文用户界面）

把枯燥的背单词升级为“每次复习都由 AI 现场出题”的交互训练：既可以出**隐藏原文的真实情景听力题**，也可以出**易混词语法填空题**。

- **示例牌组**：`英语词汇::雅思核心`（例如 `ambiguous /æmˈbɪɡjuəs/ adj.`）
- **自定义模式模板（`user_files/modes/en_quiz_coach.json`）**：
  ```json
  {
    "id": "en_quiz_coach",
    "name": "英语刷题教练",
    "output_format": "markdown",
    "quick_actions": [
      { "label": "出听力题", "prompt": "请先不要剧透，针对当前隐藏词条出一道真实情景听力题（先播放音频并隐藏原文）" },
      { "label": "出语法题", "prompt": "再针对当前词条出一道易混词语法填空题，等我作答后综合评估熟悉度并自动翻卡评分" },
      { "label": "口语造句", "prompt": "请听我用当前词条造句并评估发音与搭配" }
    ]
  }
  ```
- **交互流程**：
  1. 卡片正面保持**防剧透盲测状态**（隐藏目标单词与释义）。点击 **`出听力题`** — AI 通过 `get_current_card` 读取隐藏词条并调用 `play_audio`（`hideTranscript: true`、`lang: "en-US"`），生成可调速折叠原文听力卡与中文四选一听力题。
  2. 回复 `B` 获取即时批改并展开 **`查看原文`** 精听，再点 **`出语法题`** 完成易混词填空（`ambiguous` / `ambivalent` / `obscure`）。
  3. 提交语法题答案 `A` 后，AI 结合 `get_study_history` 与两题表现输出**全方位熟悉度评价**，并通过 `reviewer_action` **自动翻卡**（`show_answer`）展示完整词条，随后**自动按 `Good (3)` 评分**（`answer_card`）无缝切到下一张盲测卡。

![英语听力出题演示](../media/screenshots/demo_english_listening_quiz.png)
![英语语法辨析演示](../media/screenshots/demo_english_grammar_quiz.png)

<details>
<summary>展开观看动态演示（英语听力 + 语法刷题）</summary>

![英语单词刷题动图](../media/previews/demo_english_quiz.gif)

</details>

---

### 3. 英文条文背诵 — 美国宪法第四修正案逐款核查（英语界面与英语内容）

适合法考、医学指南、行业规范等需要精准背诵条文的场景：在**不翻面剧透**的情况下完成背诵核查。

- **示例牌组**：`Law::US Constitutional Law`（卡片停留在问题面，条文原文隐藏）
- **交互流程**：
  1. 学习者在侧边栏直接输入凭记忆默写的美国宪法第四修正案（Search & Seizure 与 Warrant Clause）。
  2. AI 调用 `get_current_card` 读取隐藏的条文原文，输出 **逐条款准确度核查表**（`✅ Exact` / `⚠️ Partial` / `❌ Missing: supported by Oath or affirmation`）。
  3. AI 标出遗漏的 **Warrant Clause 原文重点**、给出 Anki 评分建议（`Hard`），并通过 `reviewer_action`（`show_answer`）自动翻卡对照高亮原文。

![英文条文背诵核查演示](../media/screenshots/demo_law_statute_recitation.png)

<details>
<summary>展开观看动态演示（英文条文背诵核查）</summary>

![英文条文背诵动图](../media/previews/demo_law_statute.gif)

</details>

---

## 语音输入与语音播放（按 ACP 与模型能力自适应）

| 能力 | 实现方式 | 对 ACP / 模型的依赖 |
| :--- | :--- | :--- |
| **语音输入（麦克风按钮）** | 录制 16 kHz 单声道 WAV（WebView `AudioContext` 录音，自动兜底 Anki 原生录音器），按 ACP 规范通过 `{"type": "audio", "mimeType": "audio/wav", "data": "<base64>"}` 发送至 `session/prompt`。 | 当活动 ACP Agent 声明 `agentCapabilities.promptCapabilities.audio = true` 时自动启用；纯文本 Agent 会清晰禁用并提示不支持音频输入。 |
| **ACP 原生音频输出** | 自动解析 `session/update` 与 `session/prompt` 返回的 `ContentBlock::Audio`，在气泡内渲染带进度条与倍速的播放器。 | 任何支持音频输出的 ACP Agent/模型开箱即用。 |
| **听力题与语音朗读（`play_audio` MCP 工具）** | 任意 ACP Agent（包括纯文本的 Claude Code / Codex）均可调用 `play_audio`（或输出 ```` ```anki-audio ```` 内联块），调用 Anki 原生跨平台 TTS 或播放 `collection.media` 音频，支持 **`hideTranscript: true` 隐藏原文**用于听力训练。 | **所有** ACP Agent 与模型均支持。 |
| **回复一键朗读** | 每条 AI 回复右下角均提供朗读按钮，自动识别日/中/英/韩/俄/阿等语种并通过 Anki 原生播放器播报。 | **所有** ACP Agent 与模型均支持。 |

---

## 核心特性一览

- **16+ 内置 ACP Agent + 官方 Registry**：Claude Code、OpenAI Codex、Gemini CLI、Antigravity (`agy`)、DeepSeek Harness (`dsh`)、OpenCode、GitHub Copilot CLI、Cursor Agent、Qwen Code、Kimi CLI、Kiro CLI、Goose、Mistral Vibe、Cline CLI、Factory Droid、Pi 等，支持自定义命令与缺失 Node.js 自动引导。
- **原生支持 Magpie 本地网关**：自动识别通过 **Magpie** 本地网关（如 `127.0.0.1:3425`）转发的 CLI 配置与环境变量（覆盖 Claude Code、Codex、Gemini CLI、OpenCode、DeepSeek Harness、Qwen Code、Cline 等），在侧边栏实时展示「已连接 Magpie / Magpie 未启动」状态并支持启动后一键刷新，同时自动拉取 Magpie `/v1/models` 模型列表供侧边栏直接切换模型。
- **14 个内嵌 Anki MCP 工具**（设置页按方法独立开关）：
  - 只读与学情：`get_current_card`、`get_card_or_note`、`search_cards`、`search_notes`、`list_decks`、`list_note_types`、`get_study_history`
  - 复习与语音控制：`reviewer_action`、`play_audio`、`update_card_state`
  - 安全写回：`propose_note_patch`、`propose_new_card`、`add_tags`、`delete_notes`
- **两阶段 Diff 写回与原生 Undo**：所有笔记修改与新建卡片先以 Unified Diff 预览卡片展示，点击应用后经 `CollectionOp` 写入，支持 `Cmd+Z` / `Ctrl+Z` 一键撤销。
- **按卡组绑定本地项目目录 + 分层 `AGENTS.md`**：每个卡组可自动或手动绑定至本地笔记仓/Obsidian 库作为 ACP `cwd`，并按「全局 `AGENTS.md` → 项目 `AGENTS.md` → 学习模式」分层生效。
- **可编辑学习模式与 `{{字段}}` 快捷按钮**：内置 6 种学习模式，支持在快捷按钮中输入 `/` 插入实时卡片字段变量。
- **按模型窗口自动切新会话**：结合 ACP `usage_update` 与模型窗口表估算上下文占用，临近上限自动调用 `session/new`。
- **20 种界面语言**：自动跟随 Anki 语言或手动切换（含阿拉伯语 RTL 支持）。

---

## 快速开始

1. 构建或下载 `.ankiaddon` 安装包：
   ```bash
   python3.13 scripts/package_addon.py
   ```
2. 双击 `dist/anki_agent_sidebar.ankiaddon`（或在 Anki 中点击 **工具 → 插件 → 从文件安装...**）。
3. 重启 Anki，点击顶部工具栏 **Agent** 打开侧边栏，选择已安装的 ACP Agent（或在下拉菜单直接点击 **安装**），即可开始复习伴学。

---

## 本地开发与测试

```bash
# 构建前端侧边栏（TypeScript + Preact + Tailwind CSS v4 -> src/anki_agent_sidebar/web/）
pnpm --dir frontend install
pnpm --dir frontend typecheck && pnpm --dir frontend build

# 准备 Python 3.13 测试与 E2E 环境
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev,e2e]"

# 运行单元测试 + 真实 Anki Collection 集成测试
.venv/bin/pytest -v -m "not e2e"

# 运行真实 Anki Desktop GUI + QtWebEngine CDP 端到端测试
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py

# 校验并打包 .ankiaddon
python3.13 scripts/package_addon.py --check-only
python3.13 scripts/package_addon.py

# 自动重新录制真实演示截图、GIF 动图与 1080p YouTube 宣传视频
.venv/bin/python scripts/record_demos.py
.venv/bin/python scripts/build_promo_video.py
```

## 更多文档

- [项目工程规范 (`AGENTS.md`)](../../AGENTS.md)
- [总体技术方案与架构设计](../technical-design.md)
- [技术栈与 ACP 生态调研](../tech-stack-research.md)
- [Anki 插件开发规范与调试指南](../anki-addon-guide.md)
