"""Managed portable Node.js runtime bootstrapper for non-technical users without system Node."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_NODE_DIST_BASE_URL = "https://nodejs.org/dist"
DEFAULT_MIN_NODE_MAJOR = 24
_USER_AGENT = "anki-agent-sidebar/0.1.1"


@dataclass(frozen=True, slots=True)
class NodePlatformSpec:
    """Official nodejs.org/dist archive naming parameters for the current OS/CPU."""

    platform_token: str  # e.g. "darwin-arm64", "win-x64", "linux-x64"
    archive_ext: str  # "tar.gz" or "zip"
    is_windows: bool


@dataclass(frozen=True, slots=True)
class NodeReleaseAsset:
    """Resolved downloadable portable Node.js release archive and expected SHA-256."""

    version: str  # e.g. "v24.11.0"
    filename: str  # e.g. "node-v24.11.0-darwin-arm64.tar.gz"
    url: str
    sha256: str


def node_platform_spec(
    *,
    system: str | None = None,
    machine: str | None = None,
) -> NodePlatformSpec | None:
    """Map current OS/arch to official Node.js portable archive naming, or None if unsupported."""
    sys_name = (system if system is not None else platform.system()).strip().lower()
    arch_name = (machine if machine is not None else platform.machine()).strip().lower()

    os_map = {
        "darwin": ("darwin", "tar.gz", False),
        "linux": ("linux", "tar.gz", False),
        "windows": ("win", "zip", True),
    }
    if sys_name not in os_map:
        return None
    os_token, archive_ext, is_windows = os_map[sys_name]

    arch_map = {
        "arm64": "arm64",
        "aarch64": "arm64",
        "x86_64": "x64",
        "amd64": "x64",
    }
    arch_token = arch_map.get(arch_name)
    if arch_token is None:
        return None
    return NodePlatformSpec(
        platform_token=f"{os_token}-{arch_token}",
        archive_ext=archive_ext,
        is_windows=is_windows,
    )


def managed_runtime_root(user_files_dir: Path) -> Path:
    return user_files_dir / "runtime"


def managed_node_root(user_files_dir: Path) -> Path:
    return managed_runtime_root(user_files_dir) / "node"


def managed_node_bin_dir(user_files_dir: Path, *, is_windows: bool | None = None) -> Path:
    win = (os.name == "nt") if is_windows is None else is_windows
    root = managed_node_root(user_files_dir)
    return root if win else root / "bin"


def managed_npm_prefix(user_files_dir: Path) -> Path:
    return managed_runtime_root(user_files_dir) / "npm-global"


def managed_npm_bin_dir(user_files_dir: Path, *, is_windows: bool | None = None) -> Path:
    win = (os.name == "nt") if is_windows is None else is_windows
    prefix = managed_npm_prefix(user_files_dir)
    return prefix if win else prefix / "bin"


def managed_runtime_bin_dirs(user_files_dir: Path, *, is_windows: bool | None = None) -> list[str]:
    """Return existing managed npm-global and Node.js bin directories in priority order."""
    dirs: list[str] = []
    for candidate in (
        managed_npm_bin_dir(user_files_dir, is_windows=is_windows),
        managed_node_bin_dir(user_files_dir, is_windows=is_windows),
    ):
        if candidate.is_dir():
            dirs.append(str(candidate))
    return dirs


def has_managed_node(user_files_dir: Path, *, is_windows: bool | None = None) -> bool:
    """Return True if the portable managed Node.js binaries are present."""
    win = (os.name == "nt") if is_windows is None else is_windows
    bin_dir = managed_node_bin_dir(user_files_dir, is_windows=win)
    node_name = "node.exe" if win else "node"
    npm_name = "npm.cmd" if win else "npm"
    npx_name = "npx.cmd" if win else "npx"
    return (
        (bin_dir / node_name).is_file()
        and (bin_dir / npm_name).is_file()
        and (bin_dir / npx_name).is_file()
    )


def rewrite_npm_global_install_argv(argv: list[str], user_files_dir: Path) -> list[str]:
    """Inject --prefix <managed_npm_prefix> for `npm install -g` so no admin/sudo rights are needed."""
    if not argv:
        return list(argv)
    exe_name = Path(argv[0]).name.lower()
    if exe_name not in {"npm", "npm.cmd", "npm.exe"}:
        return list(argv)
    if not any(flag in argv[1:] for flag in ("-g", "--global")):
        return list(argv)
    if any(arg == "--prefix" or arg.startswith("--prefix=") for arg in argv[1:]):
        return list(argv)
    prefix = managed_npm_prefix(user_files_dir)
    return [argv[0], *argv[1:], "--prefix", str(prefix)]


def parse_node_major_version(version_output: str) -> int | None:
    match = re.search(r"v?(\d+)\.\d+\.\d+", version_output.strip())
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def detect_node_major_version(path: str, *, timeout: float = 3.0) -> int | None:
    """Run `node --version` using the given PATH and return its major version, or None."""
    node_bin = shutil.which("node", path=path)
    if not node_bin:
        return None
    try:
        completed = subprocess.run(
            [node_bin, "--version"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=timeout,
            check=False,
        )
        if completed.returncode == 0:
            return parse_node_major_version(completed.stdout)
    except (OSError, subprocess.SubprocessError):
        return None
    return None


def _http_get_bytes(url: str, *, timeout: float = 30.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _http_download_file(url: str, dest: Path, *, timeout: float = 180.0) -> str:
    """Download URL to dest in chunks and return its lowercase SHA-256 hex digest."""
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    hasher = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=timeout) as resp, dest.open("wb") as fh:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            hasher.update(chunk)
            fh.write(chunk)
    return hasher.hexdigest()


def parse_shasums_for_platform(
    shasums_text: str,
    platform_spec: NodePlatformSpec,
) -> tuple[str, str, str] | None:
    """Parse SHASUMS256.txt and return (version, filename, sha256) matching platform_spec."""
    pattern = re.compile(
        rf"^([0-9a-fA-F]{{64}})\s+\*?(node-(v\d+\.\d+\.\d+)-{re.escape(platform_spec.platform_token)}\.{re.escape(platform_spec.archive_ext)})$"
    )
    for line in shasums_text.splitlines():
        match = pattern.match(line.strip())
        if match:
            digest, filename, version = match.group(1).lower(), match.group(2), match.group(3)
            return (version, filename, digest)
    return None


def select_lts_version_from_index(
    index_entries: list[dict[str, Any]],
    *,
    min_major: int = DEFAULT_MIN_NODE_MAJOR,
) -> str | None:
    """Select the newest LTS Node.js version string (e.g. 'v24.11.0') with major >= min_major."""
    fallback_any: str | None = None
    for entry in index_entries:
        if not isinstance(entry, dict):
            continue
        ver = str(entry.get("version", "")).strip()
        major = parse_node_major_version(ver)
        if major is None or major < min_major:
            continue
        if fallback_any is None:
            fallback_any = ver
        if entry.get("lts"):
            return ver
    return fallback_any


def resolve_node_release_asset(
    platform_spec: NodePlatformSpec,
    *,
    min_major: int = DEFAULT_MIN_NODE_MAJOR,
    dist_base_url: str = DEFAULT_NODE_DIST_BASE_URL,
    timeout: float = 20.0,
) -> NodeReleaseAsset:
    """Resolve the latest compatible LTS Node.js portable archive URL and SHA-256."""
    base = dist_base_url.rstrip("/")
    candidate_dirs: list[str] = []

    try:
        raw_index = _http_get_bytes(f"{base}/index.json", timeout=timeout)
        parsed_index = json.loads(raw_index.decode("utf-8"))
        if isinstance(parsed_index, list):
            chosen_ver = select_lts_version_from_index(parsed_index, min_major=min_major)
            if chosen_ver:
                candidate_dirs.append(chosen_ver)
    except Exception:
        pass

    fallback_major = max(min_major, DEFAULT_MIN_NODE_MAJOR)
    candidate_dirs.append(f"latest-v{fallback_major}.x")

    last_err: Exception | None = None
    for rel_dir in candidate_dirs:
        shasums_url = f"{base}/{rel_dir}/SHASUMS256.txt"
        try:
            shasums_text = _http_get_bytes(shasums_url, timeout=timeout).decode("utf-8", errors="replace")
            matched = parse_shasums_for_platform(shasums_text, platform_spec)
            if matched is not None:
                version, filename, sha256 = matched
                return NodeReleaseAsset(
                    version=version,
                    filename=filename,
                    url=f"{base}/{rel_dir}/{filename}",
                    sha256=sha256,
                )
        except Exception as exc:
            last_err = exc

    detail = f": {last_err}" if last_err else ""
    raise RuntimeError(f"Unable to locate portable Node.js release for {platform_spec.platform_token}{detail}")


def _ensure_within_directory(base_dir: Path, target: Path) -> None:
    resolved_base = base_dir.resolve()
    resolved_target = target.resolve()
    if resolved_target != resolved_base and resolved_base not in resolved_target.parents:
        raise RuntimeError(f"Refusing unsafe archive path outside target directory: {target}")


def _extract_archive_safely(archive_path: Path, extract_dir: Path, *, archive_ext: str) -> Path:
    """Safely extract a Node.js tar.gz or zip archive and return the extracted top-level directory."""
    if archive_ext == "tar.gz":
        with tarfile.open(archive_path, "r:gz") as tf:
            for member in tf.getmembers():
                dest = extract_dir / member.name
                _ensure_within_directory(extract_dir, dest)
                if member.issym() or member.islnk():
                    link_target = (dest.parent / member.linkname) if member.issym() else (extract_dir / member.linkname)
                    _ensure_within_directory(extract_dir, link_target)
            try:
                tf.extractall(extract_dir, filter="tar")
            except TypeError:
                tf.extractall(extract_dir)
    elif archive_ext == "zip":
        with zipfile.ZipFile(archive_path, "r") as zf:
            for info in zf.infolist():
                dest = extract_dir / info.filename
                _ensure_within_directory(extract_dir, dest)
            zf.extractall(extract_dir)
    else:
        raise RuntimeError(f"Unsupported archive format: {archive_ext}")

    entries = [p for p in extract_dir.iterdir() if p.is_dir()]
    if len(entries) == 1:
        return entries[0]
    return extract_dir


def _ensure_unix_binaries_executable(node_dir: Path) -> None:
    bin_dir = node_dir / "bin"
    if not bin_dir.is_dir():
        return
    for name in ("node", "npm", "npx", "corepack"):
        candidate = bin_dir / name
        if candidate.is_file() and not candidate.is_symlink():
            try:
                candidate.chmod(candidate.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            except OSError:
                pass


def ensure_managed_node(
    user_files_dir: Path,
    *,
    min_major: int = DEFAULT_MIN_NODE_MAJOR,
    dist_base_url: str = DEFAULT_NODE_DIST_BASE_URL,
    platform_spec: NodePlatformSpec | None = None,
    timeout: float = 180.0,
) -> Path:
    """Download, verify, and install a portable Node.js runtime under user_files/runtime/node."""
    spec = platform_spec or node_platform_spec()
    if spec is None:
        raise RuntimeError(
            f"Automatic portable Node.js download is not supported on {platform.system()}/{platform.machine()}."
        )

    target_root = managed_node_root(user_files_dir)
    target_bin = managed_node_bin_dir(user_files_dir, is_windows=spec.is_windows)
    if has_managed_node(user_files_dir, is_windows=spec.is_windows):
        existing_major = detect_node_major_version(str(target_bin))
        if existing_major is not None and existing_major >= min_major:
            managed_npm_prefix(user_files_dir).mkdir(parents=True, exist_ok=True)
            return target_bin

    asset = resolve_node_release_asset(
        spec,
        min_major=min_major,
        dist_base_url=dist_base_url,
        timeout=min(timeout, 30.0),
    )

    runtime_root = managed_runtime_root(user_files_dir)
    runtime_root.mkdir(parents=True, exist_ok=True)
    managed_npm_prefix(user_files_dir).mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="node-bootstrap-", dir=str(runtime_root)) as tmp:
        tmp_path = Path(tmp)
        archive_path = tmp_path / asset.filename
        actual_sha256 = _http_download_file(asset.url, archive_path, timeout=timeout)
        if actual_sha256.lower() != asset.sha256.lower():
            raise RuntimeError(
                f"Checksum mismatch for {asset.filename}: expected {asset.sha256[:12]}, got {actual_sha256[:12]}"
            )

        extract_dir = tmp_path / "extracted"
        extract_dir.mkdir(parents=True, exist_ok=True)
        unpacked_root = _extract_archive_safely(archive_path, extract_dir, archive_ext=spec.archive_ext)
        if not spec.is_windows:
            _ensure_unix_binaries_executable(unpacked_root)

        staged_dir = runtime_root / f".node-staging-{os.getpid()}"
        if staged_dir.exists():
            shutil.rmtree(staged_dir, ignore_errors=True)
        shutil.move(str(unpacked_root), str(staged_dir))

        backup_dir = runtime_root / f".node-backup-{os.getpid()}"
        if backup_dir.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)

        try:
            if target_root.exists():
                target_root.rename(backup_dir)
            staged_dir.rename(target_root)
        except Exception:
            if backup_dir.exists() and not target_root.exists():
                backup_dir.rename(target_root)
            if staged_dir.exists():
                shutil.rmtree(staged_dir, ignore_errors=True)
            raise
        else:
            if backup_dir.exists():
                shutil.rmtree(backup_dir, ignore_errors=True)

    if not has_managed_node(user_files_dir, is_windows=spec.is_windows):
        raise RuntimeError(f"Portable Node.js archive {asset.filename} did not contain node/npm/npx binaries.")
    return target_bin
