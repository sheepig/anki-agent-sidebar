"""Tests for DeepSeek Harness (dsh) integration and zero-Node portable Node.js auto-install."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import stat
import sys
import tarfile
import time
import types
import zipfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from anki_agent_sidebar.acp.auth import AgentCredentialsStore, detect_agent_auth_status
from anki_agent_sidebar.acp.node_runtime import (
    NodePlatformSpec,
    ensure_managed_node,
    managed_npm_bin_dir,
    node_platform_spec,
    parse_shasums_for_platform,
    rewrite_npm_global_install_argv,
    select_lts_version_from_index,
)
from anki_agent_sidebar.acp.registry import (
    BUILTIN_AGENTS,
    clear_effective_path_cache,
    get_effective_path,
    resolve_launch_command,
)
from anki_agent_sidebar.acp.runtime import build_agents_ui_catalog, install_agent_workflow
from anki_agent_sidebar.addon import AddonController


def _make_fake_unix_node_tarball(version: str, platform_token: str) -> bytes:
    """Create a real .tar.gz mimicking official nodejs.org portable distribution."""
    top = f"node-{version}-{platform_token}"
    buf = io.BytesIO()
    node_script = f"#!/bin/sh\necho '{version}'\n".encode("utf-8")
    # Fake npm creates an executable `dsh` inside `<prefix>/bin/dsh` when given `--prefix <dir>`.
    npm_script = (
        "#!/bin/sh\n"
        "set -e\n"
        'prefix=""\n'
        'while [ "$#" -gt 0 ]; do\n'
        '  if [ "$1" = "--prefix" ]; then\n'
        "    shift\n"
        '    prefix="$1"\n'
        "  fi\n"
        "  shift\n"
        "done\n"
        'if [ -n "$prefix" ]; then\n'
        '  /bin/mkdir -p "$prefix/bin"\n'
        '  printf \'#!/bin/sh\\necho dsh-ok\\n\' > "$prefix/bin/dsh"\n'
        '  /bin/chmod +x "$prefix/bin/dsh"\n'
        "fi\n"
        "exit 0\n"
    ).encode("utf-8")
    npx_script = b"#!/bin/sh\necho npx-ok\n"

    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for rel, content in (
            (f"{top}/bin/node", node_script),
            (f"{top}/bin/npm", npm_script),
            (f"{top}/bin/npx", npx_script),
        ):
            info = tarfile.TarInfo(name=rel)
            info.size = len(content)
            info.mode = 0o755
            tf.addfile(info, io.BytesIO(content))
    return buf.getvalue()


def _make_fake_windows_node_zip(version: str, platform_token: str) -> bytes:
    top = f"node-{version}-{platform_token}"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{top}/node.exe", b"fake-node-exe")
        zf.writestr(f"{top}/npm.cmd", b"@echo off\r\n")
        zf.writestr(f"{top}/npx.cmd", b"@echo off\r\n")
    return buf.getvalue()


def _write_local_dist(
    dist_dir: Path,
    version: str,
    platform_spec: NodePlatformSpec,
    archive_bytes: bytes,
    *,
    override_sha256: str | None = None,
) -> str:
    """Materialize a fake nodejs.org/dist directory on disk and return its file:// base URL."""
    filename = f"node-{version}-{platform_spec.platform_token}.{platform_spec.archive_ext}"
    digest = override_sha256 or hashlib.sha256(archive_bytes).hexdigest()
    ver_dir = dist_dir / version
    ver_dir.mkdir(parents=True, exist_ok=True)
    (dist_dir / "index.json").write_text(
        json.dumps(
            [
                {"version": "v27.0.0", "lts": False},
                {"version": version, "lts": "Krypton"},
                {"version": "v22.21.0", "lts": "Jod"},
            ]
        ),
        encoding="utf-8",
    )
    (ver_dir / "SHASUMS256.txt").write_text(f"{digest}  {filename}\n", encoding="utf-8")
    (ver_dir / filename).write_bytes(archive_bytes)
    return dist_dir.as_uri()


def test_node_platform_mapping_and_release_selection() -> None:
    assert node_platform_spec(system="Darwin", machine="arm64") == NodePlatformSpec(
        "darwin-arm64", "tar.gz", False
    )
    assert node_platform_spec(system="Linux", machine="x86_64") == NodePlatformSpec(
        "linux-x64", "tar.gz", False
    )
    assert node_platform_spec(system="Windows", machine="AMD64") == NodePlatformSpec(
        "win-x64", "zip", True
    )
    assert node_platform_spec(system="Plan9", machine="mips") is None

    ver = select_lts_version_from_index(
        [
            {"version": "v25.1.0", "lts": False},
            {"version": "v24.12.0", "lts": "Krypton"},
            {"version": "v22.19.0", "lts": "Jod"},
        ],
        min_major=24,
    )
    assert ver == "v24.12.0"

    digest = "a" * 64
    parsed = parse_shasums_for_platform(
        f"{digest}  node-v24.12.0-darwin-arm64.tar.gz\n",
        NodePlatformSpec("darwin-arm64", "tar.gz", False),
    )
    assert parsed == ("v24.12.0", "node-v24.12.0-darwin-arm64.tar.gz", digest)


def test_rewrite_npm_global_install_injects_managed_prefix(tmp_path: Path) -> None:
    rewritten = rewrite_npm_global_install_argv(
        ["/tmp/node/bin/npm", "install", "-g", "@deepseek-ai/dsh"],
        tmp_path / "user_files",
    )
    assert "--prefix" in rewritten
    assert str(tmp_path / "user_files" / "runtime" / "npm-global") in rewritten


def test_ensure_managed_node_verifies_checksum_and_rejects_traversal(tmp_path: Path) -> None:
    plat = node_platform_spec()
    assert plat is not None

    # 1. Checksum mismatch must fail without leaving partial install
    good_tar = _make_fake_unix_node_tarball("v24.11.0", plat.platform_token)
    bad_url = _write_local_dist(tmp_path / "dist_bad", "v24.11.0", plat, good_tar, override_sha256="0" * 64)
    try:
        ensure_managed_node(tmp_path / "uf_bad", dist_base_url=bad_url, platform_spec=plat)
        raise AssertionError("Expected checksum mismatch error")
    except RuntimeError as exc:
        assert "Checksum mismatch" in str(exc)

    # 2. Path traversal archive must be rejected
    evil_buf = io.BytesIO()
    with tarfile.open(fileobj=evil_buf, mode="w:gz") as tf:
        data = b"pwned"
        info = tarfile.TarInfo(name="../escaped.txt")
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))
    evil_url = _write_local_dist(tmp_path / "dist_evil", "v24.11.0", plat, evil_buf.getvalue())
    try:
        ensure_managed_node(tmp_path / "uf_evil", dist_base_url=evil_url, platform_spec=plat)
        raise AssertionError("Expected unsafe archive path error")
    except RuntimeError as exc:
        assert "unsafe archive path" in str(exc).lower()

    # 3. Windows zip extraction also succeeds cleanly
    win_spec = NodePlatformSpec("win-x64", "zip", True)
    win_zip = _make_fake_windows_node_zip("v24.11.0", win_spec.platform_token)
    win_url = _write_local_dist(tmp_path / "dist_win", "v24.11.0", win_spec, win_zip)
    win_bin = ensure_managed_node(
        tmp_path / "uf_win",
        dist_base_url=win_url,
        platform_spec=win_spec,
    )
    assert (win_bin / "node.exe").is_file()
    assert (win_bin / "npm.cmd").is_file()
    assert (win_bin / "npx.cmd").is_file()


def test_zero_node_user_can_auto_install_dsh_and_npx_agents(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    if os.name == "nt":
        return

    user_files = tmp_path / "user_files"
    plat = node_platform_spec()
    assert plat is not None
    by_id = {spec.id: spec for spec in BUILTIN_AGENTS}
    dsh_spec = by_id["deepseek-harness"]
    claude_spec = by_id["claude-code"]

    # Simulate a non-programmer machine with NO node, npm, or npx anywhere on PATH.
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr("anki_agent_sidebar.acp.registry._discover_common_bin_dirs", lambda: [])
    monkeypatch.setattr("anki_agent_sidebar.acp.registry._probe_login_shell_path", lambda: "")
    clear_effective_path_cache()

    creds = AgentCredentialsStore(user_files / "agent_credentials.json")
    agents_ui, available_ids = build_agents_ui_catalog(
        [dsh_spec, claude_spec],
        credentials=creds,
        runtime_auth_status={},
        installing_agents=set(),
        user_files_dir=user_files,
    )
    assert available_ids == []
    ui_by_id = {item["id"]: item for item in agents_ui}
    assert ui_by_id["deepseek-harness"]["available"] is False
    assert ui_by_id["deepseek-harness"]["canAutoInstall"] is True
    assert ui_by_id["claude-code"]["available"] is False
    assert ui_by_id["claude-code"]["canAutoInstall"] is True

    archive = _make_fake_unix_node_tarball("v24.11.0", plat.platform_token)
    dist_url = _write_local_dist(tmp_path / "dist_zero", "v24.11.0", plat, archive)
    progress_stages: list[str] = []

    ok, detail = asyncio.run(
        install_agent_workflow(
            dsh_spec,
            user_files_dir=user_files,
            on_progress=progress_stages.append,
            dist_base_url=dist_url,
        )
    )

    assert ok is True, detail
    assert progress_stages == ["node_start", "node_ready", "agent_start"]

    # After one click, both dsh and npx-based agents (like Claude Code) become available.
    clear_effective_path_cache()
    dsh_argv, dsh_available = resolve_launch_command(dsh_spec, user_files_dir=user_files)
    claude_argv, claude_available = resolve_launch_command(claude_spec, user_files_dir=user_files)
    assert dsh_available is True
    assert Path(dsh_argv[0]).parent == managed_npm_bin_dir(user_files)
    assert dsh_argv[1:] == ["--profile", "acp"]
    assert claude_available is True
    assert Path(claude_argv[0]).name == "npx"


def test_outdated_system_node_bootstraps_compatible_managed_node_for_dsh(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    if os.name == "nt":
        return

    user_files = tmp_path / "user_files"
    old_bin = tmp_path / "old-node-bin"
    old_bin.mkdir()
    for name, body in (
        ("node", "#!/bin/sh\necho 'v18.20.0'\n"),
        ("npm", "#!/bin/sh\nexit 99\n"),
        ("npx", "#!/bin/sh\nexit 99\n"),
    ):
        script = old_bin / name
        script.write_text(body, encoding="utf-8")
        script.chmod(script.stat().st_mode | stat.S_IEXEC)

    monkeypatch.setenv("PATH", str(old_bin))
    monkeypatch.setattr("anki_agent_sidebar.acp.registry._discover_common_bin_dirs", lambda: [])
    monkeypatch.setattr("anki_agent_sidebar.acp.registry._probe_login_shell_path", lambda: "")
    clear_effective_path_cache()

    plat = node_platform_spec()
    assert plat is not None
    dsh_spec = next(spec for spec in BUILTIN_AGENTS if spec.id == "deepseek-harness")
    archive = _make_fake_unix_node_tarball("v24.12.0", plat.platform_token)
    dist_url = _write_local_dist(tmp_path / "dist_old", "v24.12.0", plat, archive)
    stages: list[str] = []

    ok, detail = asyncio.run(
        install_agent_workflow(
            dsh_spec,
            user_files_dir=user_files,
            on_progress=stages.append,
            dist_base_url=dist_url,
        )
    )

    assert ok is True, detail
    assert stages == ["node_start", "node_ready", "agent_start"]
    effective = get_effective_path(refresh=True, user_files_dir=user_files)
    assert effective.split(os.pathsep)[0] == str(managed_npm_bin_dir(user_files))


def test_dsh_local_auth_detection_via_dsh_home_and_env(tmp_path: Path) -> None:
    dsh_spec = next(spec for spec in BUILTIN_AGENTS if spec.id == "deepseek-harness")

    unauth = detect_agent_auth_status(dsh_spec, home_dir=tmp_path, environ={})
    assert unauth.logged_in is False

    env_auth = detect_agent_auth_status(
        dsh_spec,
        home_dir=tmp_path,
        environ={"DEEPSEEK_API_KEY": "sk-test"},
    )
    assert env_auth.logged_in is True
    assert env_auth.source == "env_var"
    assert env_auth.account == "DEEPSEEK_API_KEY"

    custom_dsh_home = tmp_path / "custom-dsh"
    custom_dsh_home.mkdir()
    (custom_dsh_home / "settings.yaml").write_text("provider: deepseek-official\n", encoding="utf-8")
    cli_auth = detect_agent_auth_status(
        dsh_spec,
        home_dir=tmp_path,
        environ={"DSH_HOME": str(custom_dsh_home)},
    )
    assert cli_auth.logged_in is True
    assert cli_auth.source == "local_cli"


def test_controller_install_agent_bootstraps_node_and_selects_npx_agent(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    if os.name == "nt":
        return

    user_files = tmp_path / "user_files"
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr("anki_agent_sidebar.acp.registry._discover_common_bin_dirs", lambda: [])
    monkeypatch.setattr("anki_agent_sidebar.acp.registry._probe_login_shell_path", lambda: "")
    clear_effective_path_cache()

    plat = node_platform_spec()
    assert plat is not None
    archive = _make_fake_unix_node_tarball("v24.11.0", plat.platform_token)
    dist_url = _write_local_dist(tmp_path / "dist_ctrl", "v24.11.0", plat, archive)

    class _FakeAddonManager:
        def __init__(self) -> None:
            self.config: dict[str, Any] = {"language": "zh"}

        def getConfig(self, _name: str) -> dict[str, Any]:
            return dict(self.config)

        def writeConfig(self, _name: str, cfg: dict[str, Any]) -> None:
            self.config = dict(cfg)

        def addonFromModule(self, module_name: str) -> str:
            return module_name

    class _RecordingDock:
        def __init__(self) -> None:
            self.events: list[tuple[str, dict[str, Any]]] = []

        def push_event(self, event_type: str, payload: dict[str, Any]) -> None:
            self.events.append((event_type, payload))

    mw = types.SimpleNamespace(addonManager=_FakeAddonManager())
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=user_files)
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]

    async def _patched_workflow(spec: Any, **kwargs: Any) -> tuple[bool, str]:
        kwargs.setdefault("dist_base_url", dist_url)
        return await install_agent_workflow(spec, **kwargs)

    monkeypatch.setattr("anki_agent_sidebar.addon.install_agent_workflow", _patched_workflow)

    controller._handle_frontend_command({"action": "install_agent", "agentId": "claude-code"})

    deadline = time.time() + 10.0
    while time.time() < deadline:
        if "claude-code" not in controller._installing_agents and controller._active_agent_id == "claude-code":
            break
        time.sleep(0.05)

    try:
        assert controller._active_agent_id == "claude-code"
        sys_msgs = [p["message"] for t, p in dock.events if t == "system_message"]
        assert any("Node.js" in msg for msg in sys_msgs)
        assert any("安装完成" in msg for msg in sys_msgs)
    finally:
        if controller._runtime is not None:
            controller._runtime.stop()
