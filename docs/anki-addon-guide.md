# Anki Desktop 插件开发规范与调试指南

本手册基于 Anki 官方 Add-on 文档（`addon-docs.ankiweb.net`）及本机 Anki 26.5（PyQt6 + Python 3.13）实测环境整理，作为本仓库开发、调试与发布的标准参考。

## 1. Anki 插件目录与关键文件规范

Anki 启动时会扫描数据目录下的 `addons21/<package_id>/` 文件夹，并导入其 `__init__.py`。

各平台默认 `addons21` 路径：
- **macOS**：`~/Library/Application Support/Anki2/addons21/`
- **Linux**：`~/.local/share/Anki2/addons21/`
- **Windows**：`%APPDATA%\Anki2\addons21\`

### 1.1 标准文件职责

| 文件 / 目录 | 作用 | 是否打入 `.ankiaddon` |
| :--- | :--- | :--- |
| `__init__.py` | 插件唯一入口，Anki 启动时自动执行 | 是 |
| `manifest.json` | 离线 `.ankiaddon` 安装必需的元数据（`package`、`name`、`human_version`、`min_point_version` 等） | 是（离线包必需；发布至 AnkiWeb 时 AnkiWeb 会自行生成/管理） |
| `config.json` | 插件默认配置 JSON；通过 `mw.addonManager.getConfig(__name__)` 读取 | 是 |
| `config.md` | Anki `Tools -> Add-ons -> Config` 弹窗中展示的 Markdown 配置说明 | 是 |
| `meta.json` | Anki 自动维护的本地状态与用户修改后的配置覆盖值 | **否**（严禁提交或打包） |
| `user_files/` | 持久化用户数据目录（SQLite、自定义模式、缓存）；**插件更新时 Anki 会保留此目录** | **否**（运行期创建） |
| `web/` | 侧边栏前端静态资源（HTML/CSS/JS），须经 `setWebExports` 暴露 | 是 |

### 1.2 `manifest.json` 版本号规则

从 Anki 23.10 起，点版本号采用 6 位整数 `YYMMDD` 格式：
- `240600` = Anki 24.06
- `250200` = Anki 25.02
- `250700` = Anki 25.07（引入 `uv` Launcher + Python 3.13）
- `260500` = Anki 26.5

字段语义：
- `min_point_version`：低于此版本的 Anki 将拒绝安装该 `.ankiaddon`。
- `max_point_version`：正数表示“已测试到的版本”（仅提示）；负数表示硬上限（超过 `abs(n)` 将视为不兼容）。

---

## 2. Anki 运行时与编码规范

### 2.1 Qt6 / PyQt 导入与对象生命周期
- **必须通过 `aqt.qt` 导入 Qt 类**（例如 `from aqt.qt import QDockWidget, Qt, QAction`），严禁直接 `import PyQt6` 或 `import PyQt5`。
- **防止顶层组件被 GC 回收**：所有 `QDockWidget`、`QDialog`、`QAction` 必须挂在 `mw` 或持久对象属性上，不能只存在局部作用域。

### 2.2 现代 Hooks（`aqt.gui_hooks`）

严禁使用已废弃的字符串老钩子（如 `addHook`），统一使用强类型 `aqt.gui_hooks`：

| Hook | 参数签名 | 本插件用途 |
| :--- | :--- | :--- |
| `profile_did_open` | `()` | 初始化侧边栏 Dock、加载配置与 SQLite、启动后台 `asyncio` 线程与本地 MCP Server |
| `profile_will_close` | `()` | 停止所有 ACP Agent 子进程、关闭 MCP Server 与数据库连接、注销清理资源 |
| `state_did_change` | `(new_state, old_state)` | 感知 `deckBrowser` / `overview` / `review` 切换，控制侧边栏上下文状态 |
| `reviewer_did_show_question` | `(card)` | 同步当前卡片 Question 阶段上下文 |
| `reviewer_did_show_answer` | `(card)` | 同步当前卡片 Answer 阶段上下文 |
| `reviewer_did_answer_card` | `(reviewer, card, ease)` | 记录评分反馈（1=Again, 2=Hard, 3=Good, 4=Easy），驱动错题总结与下一题准备 |
| `reviewer_will_end` | `()` | 离开复习界面时归档或挂起当前学习会话 |
| `webview_did_receive_js_message` | `(handled, message, context)` | 扩展捕获或配合 `AnkiWebView.set_bridge_command` 处理前端 `pycmd` 消息 |

### 2.3 WebView 资源暴露与前后端通信

1. **暴露 `web/` 目录**：
   ```python
   mw.addonManager.setWebExports(__name__, r"web/.*")
   ```
2. **加载静态资源**：通过 `/_addons/<addon_pkg>/web/sidebar.js` 与 `sidebar.css` 引用，避免直接暴露本地文件路径。
3. **JS -> Python**：使用 `AnkiWebView.set_bridge_command(handler, context)`，前端调用 `pycmd("sidebar:" + JSON.stringify(payload))`。
4. **Python -> JS**：必须在 Qt 主线程调用 `webview.eval(f"window.AnkiSidebar.onEvent({json.dumps(event)})")` 推送流式 Token 和状态变更。

### 2.4 数据库线程安全与 Undo 规范

- **只读耗时操作**（如全文搜索相关笔记、统计复习记录）：使用 `aqt.operations.QueryOp(parent=mw, op=..., success=...).run_in_background()`。
- **数据写入操作**（如补充笔记字段、添加标签、创建子卡片）：必须使用 `aqt.operations.CollectionOp(parent=mw, op=...).success(...).run_in_background()`，并在回调里刷新当前 Reviewer / Browser 界面，从而自动融入 Anki 原生 Undo 栈（用户可随时 `Cmd+Z` / `Ctrl+Z` 撤销 Agent 的修改）。
- **切回主线程**：后台 `asyncio` 线程更新 UI 时必须调用 `mw.taskman.run_on_main(fn)`。

### 2.5 依赖与打包规范

- Anki 25.07+ / 26.x 使用 `uv` 托管 Python 3.13，且不提供插件运行时 `pip install`。
- 本项目坚持**运行时纯 Python 标准库**策略，不打包任何原生扩展 `.so/.pyd`，确保一份 `.ankiaddon` 兼容 macOS (arm64/x64)、Windows、Linux。

---

## 3. 本地开发与调试方式

### 3.1 软链接本地开发（推荐日常工作流）

不要手动复制代码到 `addons21`，直接用仓库自带脚本创建符号链接：

```bash
# 先预览将要创建的链接路径
python3.13 scripts/link_addon.py --dry-run

# 创建软链接到 ~/Library/Application Support/Anki2/addons21/anki_agent_sidebar
python3.13 scripts/link_addon.py

# 如需卸载软链接
python3.13 scripts/link_addon.py --unlink
```

> 修改 `src/anki_agent_sidebar/web/` 下的 JS/CSS 后，在侧边栏触发刷新或 DevTools 重载即可生效；修改 Python 代码后重启 Anki 生效。

### 3.2 终端启动 Anki + QtWebEngine Chrome DevTools 调试

在 macOS 上通过仓库提供的脚本启动 Anki：

```bash
./scripts/debug_anki.sh
```

该脚本等价于：
```bash
export QTWEBENGINE_REMOTE_DEBUGGING=8080
export QTWEBENGINE_CHROMIUM_FLAGS="--remote-allow-origins=http://localhost:8080"
/Applications/Anki.app/Contents/MacOS/Anki
```

调试方式：
1. **查看 Python 日志与 traceback**：直接观察终端 stdout/stderr 输出。
2. **调试侧边栏前端（HTML/CSS/JS/Console）**：在 Chrome 或 Edge 中打开 `http://localhost:8080`，点击侧边栏对应的 WebView 目标即可进入完整 Chrome DevTools。

### 3.3 Anki 内置 Python Debug Console

在运行中的 Anki 主窗口按下快捷键打开内置 REPL（macOS：`Cmd+Shift+;`；Windows/Linux：`Ctrl+Shift+;`）：
- 执行代码块：`Cmd+Return` / `Ctrl+Return`
- 格式化输出选中表达式（自动包裹 `pp(...)`）：`Cmd+Shift+Return` / `Ctrl+Shift+Return`
- 常用探针示例：
  ```python
  # 查看已加载的本插件控制器与状态
  pp(getattr(mw, "_anki_agent_sidebar", None))

  # 查看当前卡片 ID 与字段
  pp(mw.reviewer.card.note().items() if mw.reviewer and mw.reviewer.card else None)

  # 查看当前插件配置
  pp(mw.addonManager.getConfig("anki_agent_sidebar"))
  ```

### 3.4 自动化测试体系（单元 / 真实 Anki 后端集成 / 真实 GUI CDP E2E）

```bash
# 1. 准备 .venv 测试环境（安装 anki / aqt / pytest / ruff / mypy）
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev,e2e]"

# 2. 单元测试 + 真实 Anki Collection 后端集成测试（无 GUI，验证 revlog/写回/Undo）
.venv/bin/pytest -v -m "not e2e"

# 3. 真实 Anki Desktop GUI + QtWebEngine CDP 全链路 E2E
#    通过 ANKI_SINGLE_INSTANCE_KEY + 临时 -b 目录完全隔离，不会影响正在运行的个人 Anki
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py
```

在无头 Linux CI 环境下运行 E2E 测试时，使用 `xvfb-run -a .venv/bin/pytest -v tests/e2e/test_anki_e2e.py`。

### 3.5 构建与安装 `.ankiaddon` 离线包

```bash
# 仅校验 manifest.json 与 config.json 合法性
python3.13 scripts/package_addon.py --check-only

# 生成 dist/anki_agent_sidebar.ankiaddon
python3.13 scripts/package_addon.py
```

生成的 `.ankiaddon` 文件可直接双击用 Anki 打开，或在 Anki 中通过 `Tools -> Add-ons -> Install from file...` 安装测试。
