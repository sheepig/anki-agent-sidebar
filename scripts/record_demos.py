#!/usr/bin/env python3
"""Automated real Anki Desktop GUI recorder for guided showcase demos.

Runs an isolated Anki Desktop window (1360x765 logical / 2720x1530 Retina) with the real
Anki Agent Sidebar add-on, real embedded Anki MCP Server, real styled Anki decks, and
real spoken audio tracks. Records full-resolution 2720x1530 clips AND exact normalized
screen coordinates of every clicked UI control into timeline.json so build_promo_video.py
can render pixel-accurate cursor guidance, click ripples, and smooth Screen Studio zooms.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
ADDON_SRC = REPO_ROOT / "src" / "anki_agent_sidebar"
DEMO_AGENT = REPO_ROOT / "scripts" / "demo_acp_agent.py"
KYOTO_IMAGE = REPO_ROOT / "docs" / "media" / "assets" / "kyoto_cafe_scene.jpg"
WORK_DIR = Path(
    os.environ.get(
        "ANKI_DEMO_WORK_DIR",
        str(Path(tempfile.gettempdir()) / "anki_agent_sidebar_demo_capture"),
    )
)
SCREENSHOTS_DIR = REPO_ROOT / "docs" / "media" / "screenshots"
CLIPS_DIR = WORK_DIR / "clips"
AUDIO_DIR = WORK_DIR / "audio"
TIMELINE_JSON = WORK_DIR / "timeline.json"


def _synthesize_wav(text: str, voice: str, out_wav: Path, *, rate: int = 165) -> bytes:
    """Synthesize clean 16kHz mono WAV using macOS `say` + `ffmpeg`."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_aiff = out_wav.with_suffix(".aiff")
    subprocess.run(
        ["say", "-v", voice, "-r", str(rate), "-o", str(tmp_aiff), text],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(tmp_aiff),
            "-ar",
            "16000",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        check=True,
    )
    tmp_aiff.unlink(missing_ok=True)
    return out_wav.read_bytes()


def _create_note_type(
    col: Any,
    name: str,
    fields: list[str],
    qfmt: str,
    afmt: str,
    css: str,
) -> dict[str, Any]:
    mm = col.models
    model = mm.new(name)
    for fname in fields:
        mm.add_field(model, mm.new_field(fname))
    tmpl = mm.new_template("Card 1")
    tmpl["qfmt"] = qfmt
    tmpl["afmt"] = afmt
    mm.add_template(model, tmpl)
    model["css"] = css
    mm.add(model)
    return mm.by_name(name)


def _seed_demo_environment(base_dir: Path) -> dict[str, int]:
    from anki.collection import Collection
    from aqt.profiles import ProfileManager

    if base_dir.exists():
        shutil.rmtree(base_dir)
    base_dir.mkdir(parents=True, exist_ok=True)

    addons_dir = base_dir / "addons21"
    addons_dir.mkdir(parents=True, exist_ok=True)
    addon_dst = addons_dir / "anki_agent_sidebar"
    shutil.copytree(
        ADDON_SRC,
        addon_dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "meta.json", "user_files", ".DS_Store"),
    )

    modes_dir = addon_dst / "user_files" / "modes"
    modes_dir.mkdir(parents=True, exist_ok=True)
    (modes_dir / "en_quiz_coach.json").write_text(
        json.dumps(
            {
                "id": "en_quiz_coach",
                "name": "英语刷题教练",
                "description": "不剧透正面答案，结合听力与语法综合评估熟悉度并自动翻卡评分",
                "output_format": "markdown",
                "allowed_tools": [
                    "get_current_card",
                    "get_study_history",
                    "play_audio",
                    "reviewer_action",
                    "propose_note_patch",
                ],
                "quick_actions": [
                    {
                        "label": "出听力题",
                        "prompt": "请先不要剧透，针对当前隐藏词条出一道真实情景听力题（先播放音频并隐藏原文）",
                    },
                    {
                        "label": "出语法题",
                        "prompt": "再针对当前词条出一道易混词语法填空题，等我作答后综合评估熟悉度并自动翻卡评分",
                    },
                    {
                        "label": "口语造句",
                        "prompt": "请听我用当前词条造句并评估发音与搭配",
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (modes_dir / "statute_recitation.json").write_text(
        json.dumps(
            {
                "id": "statute_recitation",
                "name": "Statute Recitation",
                "description": "Audit verbatim legal statute recitations clause by clause",
                "output_format": "markdown",
                "allowed_tools": ["get_current_card", "reviewer_action"],
                "quick_actions": [
                    {
                        "label": "Grade Recitation",
                        "prompt": "Audit my recitation of {{Title}} against the exact statutory text.",
                    },
                    {
                        "label": "Missing Clauses",
                        "prompt": "Highlight exact statutory phrases I missed on {{Title}}.",
                    },
                    {
                        "label": "Bar Hypothetical",
                        "prompt": "Give a short bar-exam hypothetical applying {{Title}}.",
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    demo_config = {
        "language": "en",
        "default_agent_id": "gemini-demo",
        "default_mode_id": "tutor",
        "auto_open_on_review": True,
        "sync_card_context": True,
        "auto_sync_registry": False,
        "permissions": {
            "auto_allow_all_tools": True,
            "require_confirm_note_write": True,
        },
        "custom_agents": [
            {
                "id": "gemini-demo",
                "name": "Gemini CLI (ACP)",
                "description": "Audio-capable ACP Agent",
                "command": sys.executable,
                "args": ["-u", str(DEMO_AGENT)],
            }
        ],
    }
    (addon_dst / "meta.json").write_text(
        json.dumps({"name": "Anki Agent Sidebar (ACP)", "mod": 1, "config": demo_config}, indent=2),
        encoding="utf-8",
    )

    # Seed realistic layered Global + Deck Project AGENTS.md so Settings -> Prompts looks rich on camera
    global_agents_md = addon_dst / "user_files" / "AGENTS.md"
    global_agents_md.parent.mkdir(parents=True, exist_ok=True)
    global_agents_md.write_text(
        "# Global Anki Study Instructions\n\n"
        "- Adapt explanations to the learner's goals instead of repeating static card text.\n"
        "- Track recurring mistakes across sessions and adjust follow-up drills.\n"
        "- Propose concise card note improvements via propose_note_patch when helpful.\n",
        encoding="utf-8",
    )
    jp_proj_dir = addon_dst / "user_files" / "projects" / "japanese_immersion"
    jp_proj_dir.mkdir(parents=True, exist_ok=True)
    (jp_proj_dir / "AGENTS.md").write_text(
        "# Japanese::Immersion Project Notes\n\n"
        "- Focus on JLPT N3/N2 natural spoken nuance and polite café/daily expressions.\n"
        "- Coach pitch accent and attach ja-JP shadowing clips when the learner speaks.\n",
        encoding="utf-8",
    )

    pm = ProfileManager(base=str(base_dir))
    pm.setupMeta()
    pm.setLang("en")
    pm.create("DemoProfile")
    pm.load("DemoProfile")
    pm.set_last_loaded_profile_name("DemoProfile")
    pm.save()

    profile_dir = base_dir / "DemoProfile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    col = Collection(str(profile_dir / "collection.anki2"))
    try:
        media_dir = Path(col.media.dir())
        shutil.copy2(KYOTO_IMAGE, media_dir / "kyoto_cafe_scene.jpg")

        # 1. Japanese Immersion Deck (English Learner)
        jp_did = int(col.decks.id("Japanese::Immersion"))
        jp_css = """
        .card {
          font-family: -apple-system, BlinkMacSystemFont, "Hiragino Sans", "Yu Gothic", sans-serif;
          background: #faf9f6;
          color: #1f2430;
          padding: 20px 26px;
          margin: 0;
        }
        .jp-wrap { max-width: 680px; margin: 0 auto; text-align: left; }
        .jp-badge { display: inline-block; font-size: 11px; font-weight: 600; letter-spacing: .04em; color: #b45309; background: #fef3c7; border: 1px solid #fde68a; border-radius: 999px; padding: 3px 10px; margin-bottom: 12px; }
        .jp-photo { width: 100%; max-height: 300px; object-fit: cover; border-radius: 14px; box-shadow: 0 10px 26px rgba(17,24,39,.12); display: block; margin-bottom: 16px; }
        .jp-sentence { font-size: 25px; font-weight: 700; line-height: 1.5; color: #111827; margin-bottom: 8px; }
        .jp-reading { font-size: 14px; color: #64748b; margin-bottom: 14px; }
        .jp-divider { border: 0; border-top: 1px solid #e5e7eb; margin: 14px 0; }
        .jp-meaning { font-size: 18px; font-weight: 600; color: #1d4ed8; margin-bottom: 10px; }
        .jp-notes { font-size: 13.5px; line-height: 1.6; color: #334155; background: #ffffff; border: 1px solid #e2e8f0; border-left: 3px solid #1d4ed8; border-radius: 8px; padding: 10px 14px; }
        """
        jp_model = _create_note_type(
            col,
            "Japanese Immersion",
            ["Scene", "Sentence", "Reading", "Meaning", "Notes"],
            '<div class="jp-wrap"><span class="jp-badge">JLPT N3 · KYOTO KISSATEN</span>{{Scene}}<div class="jp-sentence">{{Sentence}}</div></div>',
            '<div class="jp-wrap"><span class="jp-badge">JLPT N3 · KYOTO KISSATEN</span>{{Scene}}<div class="jp-sentence">{{Sentence}}</div><div class="jp-reading">{{Reading}}</div><hr class="jp-divider"><div class="jp-meaning">{{Meaning}}</div><div class="jp-notes">{{Notes}}</div></div>',
            jp_css,
        )
        n_jp = col.new_note(jp_model)
        n_jp["Scene"] = '<img class="jp-photo" src="kyoto_cafe_scene.jpg">'
        n_jp["Sentence"] = "窓際の席が空いていたら、そこに座りたいんですが。"
        n_jp["Reading"] = "まどぎわの せきが あいていたら、そこに すわりたいんですが。"
        n_jp["Meaning"] = "If there's a window seat available, I'd love to sit there."
        n_jp["Notes"] = "窓際 (まどぎわ) = by the window · 空く (あく) = to become vacant"
        n_jp.tags = ["japanese", "immersion", "cafe"]
        col.add_note(n_jp, jp_did)

        # 2. English Vocab Deck (Chinese Learner — blind spoiler-free front, reveal on flip!)
        en_did = int(col.decks.id("英语词汇::雅思核心"))
        en_css = """
        .card {
          font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "PingFang SC", sans-serif;
          background: #f8fafc;
          color: #0f172a;
          padding: 36px 28px;
          margin: 0;
        }
        .vocab-card { max-width: 600px; margin: 18px auto; background: #ffffff; border: 1px solid #e2e8f0; border-radius: 16px; padding: 30px 32px; box-shadow: 0 12px 30px rgba(15,23,42,.06); text-align: left; }
        .vocab-tag { display: inline-block; font-size: 11.5px; font-weight: 600; color: #1d4ed8; background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 999px; padding: 3px 10px; margin-bottom: 14px; }
        .vocab-blind-box { background: linear-gradient(135deg, #f8fafc 0%, #eff6ff 100%); border: 1.5px dashed #93c5fd; border-radius: 12px; padding: 22px 24px; margin-bottom: 14px; }
        .vocab-blind-title { font-size: 24px; font-weight: 800; color: #1e3a8a; margin-bottom: 8px; }
        .vocab-blind-sub { font-size: 14px; line-height: 1.6; color: #475569; }
        .vocab-word { font-size: 42px; font-weight: 800; letter-spacing: -.02em; color: #0f172a; margin-bottom: 8px; }
        .vocab-phonetic { font-size: 16px; color: #64748b; font-family: ui-monospace, Menlo, monospace; margin-bottom: 18px; }
        .vocab-pos { display: inline-block; font-size: 12px; font-weight: 600; color: #047857; background: #ecfdf5; border-radius: 6px; padding: 2px 7px; margin-right: 8px; font-family: sans-serif; }
        .vocab-divider { border: 0; border-top: 1px solid #e2e8f0; margin: 18px 0; }
        .vocab-meaning { font-size: 20px; font-weight: 700; color: #1e293b; margin-bottom: 12px; }
        .vocab-example { font-size: 15px; line-height: 1.65; color: #334155; background: #f8fafc; border-left: 3px solid #3b82f6; padding: 10px 14px; border-radius: 6px; margin-bottom: 12px; }
        .vocab-notes { font-size: 13px; color: #64748b; }
        """
        en_model = _create_note_type(
            col,
            "English Vocab IELTS",
            ["CardNum", "Word", "Phonetic", "Meaning", "Example", "Notes"],
            '<div class="vocab-card"><span class="vocab-tag">雅思核心词汇 · 盲测模式 {{CardNum}}</span><div class="vocab-blind-box"><div class="vocab-blind-title">🎧 词条已隐藏 · 等待 AI 出题</div><div class="vocab-blind-sub">请先在右侧完成「出听力题」或「出语法题」，做完后由 AI 自动翻面核对并综合评分。</div></div><div class="vocab-notes">防剧透提示：正面不展示目标词与释义，确保真实听力与语境检验效果</div></div>',
            '<div class="vocab-card"><span class="vocab-tag">雅思核心词汇 · IELTS Band 7+ {{CardNum}}</span><div class="vocab-word">{{Word}}</div><div class="vocab-phonetic"><span class="vocab-pos">adj.</span>{{Phonetic}}</div><hr class="vocab-divider"><div class="vocab-meaning">{{Meaning}}</div><div class="vocab-example">{{Example}}</div><div class="vocab-notes">{{Notes}}</div></div>',
            en_css,
        )
        n_en = col.new_note(en_model)
        n_en["CardNum"] = "#01"
        n_en["Word"] = "ambiguous"
        n_en["Phonetic"] = "/æmˈbɪɡjuəs/"
        n_en["Meaning"] = "模棱两可的；含糊不清的；有多种解读的"
        n_en["Example"] = "The wording of the contract was deliberately <b>ambiguous</b>."
        n_en["Notes"] = "词根拆解：ambi-（双向）+ agere（驱动）→ 往两个方向走 → 含糊不清"
        n_en.tags = ["ielts", "academic", "vocab"]
        col.add_note(n_en, en_did)

        n_en2 = col.new_note(en_model)
        n_en2["CardNum"] = "#02"
        n_en2["Word"] = "meticulous"
        n_en2["Phonetic"] = "/məˈtɪkjələs/"
        n_en2["Meaning"] = "一丝不苟的；极其细致的"
        n_en2["Example"] = "She kept <b>meticulous</b> records of every experiment."
        n_en2["Notes"] = "常用于描述研究、计划或细节把控极其严谨"
        n_en2.tags = ["ielts", "academic", "vocab"]
        col.add_note(n_en2, en_did)

        # 3. English Legal Statute Deck (English Learner)
        law_did = int(col.decks.id("Law::US Constitutional Law"))
        law_css = """
        .card {
          font-family: Georgia, "Times New Roman", serif;
          background: #f6f7f9;
          color: #111827;
          padding: 32px 26px;
          margin: 0;
        }
        .law-card { max-width: 640px; margin: 10px auto; background: #ffffff; border: 1px solid #d5dbe5; border-top: 4px solid #1e3a8a; border-radius: 12px; padding: 26px 30px; box-shadow: 0 10px 26px rgba(15,23,42,.06); text-align: left; }
        .law-kicker { font-family: -apple-system, sans-serif; font-size: 11px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: #1e3a8a; margin-bottom: 8px; }
        .law-title { font-size: 26px; font-weight: 700; color: #0f172a; margin-bottom: 14px; }
        .law-prompt { font-family: -apple-system, sans-serif; font-size: 15px; line-height: 1.6; color: #334155; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px 16px; }
        .law-divider { border: 0; border-top: 1px solid #e2e8f0; margin: 18px 0; }
        .law-statute { font-size: 16.5px; line-height: 1.75; color: #0f172a; background: #fffbeb; border-left: 3px solid #b45309; padding: 14px 16px; border-radius: 6px; margin-bottom: 14px; }
        .law-statute mark { background: #fde68a; color: #78350f; padding: 1px 4px; border-radius: 3px; }
        .law-elements { font-family: -apple-system, sans-serif; font-size: 13px; line-height: 1.6; color: #475569; }
        """
        law_model = _create_note_type(
            col,
            "Legal Statute",
            ["Title", "Prompt", "StatuteText", "Elements"],
            '<div class="law-card"><div class="law-kicker">U.S. Constitution · Bill of Rights</div><div class="law-title">{{Title}}</div><div class="law-prompt">{{Prompt}}</div></div>',
            '<div class="law-card"><div class="law-kicker">U.S. Constitution · Bill of Rights</div><div class="law-title">{{Title}}</div><div class="law-prompt">{{Prompt}}</div><hr class="law-divider"><div class="law-statute">{{StatuteText}}</div><div class="law-elements">{{Elements}}</div></div>',
            law_css,
        )
        n_law = col.new_note(law_model)
        n_law["Title"] = "Fourth Amendment — Search & Seizure"
        n_law["Prompt"] = "Recite verbatim the two core clauses: (1) the right against unreasonable searches and seizures, and (2) the Warrant Clause requirements."
        n_law["StatuteText"] = (
            "“The right of the people to be secure in their <b>persons, houses, papers, and effects</b>, "
            "against unreasonable searches and seizures, shall not be violated, and no Warrants shall issue, "
            "but upon <mark>probable cause</mark>, supported by <mark>Oath or affirmation</mark>, "
            "and <mark>particularly describing</mark> the place to be searched, and the <mark>persons or things to be seized</mark>.”"
        )
        n_law["Elements"] = "<b>Key Requirements:</b> 1) Protected scope (persons, houses, papers, effects) · 2) Probable cause · 3) Oath or affirmation · 4) Particularity (place + persons/things)"
        n_law.tags = ["constitutional_law", "bar_prep", "fourth_amendment"]
        col.add_note(n_law, law_did)

        col.decks.select(jp_did)
        return {"jp": jp_did, "en": en_did, "law": law_did}
    finally:
        col.close()


class FrameRecorder:
    """Pipes live Retina Qt window frames (2720x1530) directly into an H.264 MP4 via ffmpeg."""

    def __init__(self, mw: Any, out_mp4: Path, *, fps: int = 24) -> None:
        self._mw = mw
        self._out_mp4 = out_mp4
        self._fps = fps
        self._proc: subprocess.Popen[bytes] | None = None
        self._timer: Any = None
        self._width = 0
        self._height = 0
        self._frames = 0
        self._started_at = 0.0
        self.markers: dict[str, float] = {}
        self.targets: dict[str, dict[str, float]] = {}

    @property
    def current_sec(self) -> float:
        return round(self._frames / self._fps, 3)

    def mark(self, name: str) -> float:
        t = self.current_sec
        self.markers[name] = t
        return t

    def record_target(self, name: str, nx: float, ny: float) -> None:
        self.targets[name] = {
            "x": round(max(0.0, min(1.0, nx)), 4),
            "y": round(max(0.0, min(1.0, ny)), 4),
            "t": self.current_sec,
        }

    def start(self) -> None:
        from aqt.qt import QImage, QTimer

        self._out_mp4.parent.mkdir(parents=True, exist_ok=True)
        first = self._mw.grab().toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        self._width = first.width()
        self._height = first.height()
        # Keep full Retina resolution (2720x1530) so downstream Screen Studio 1.4x zoom stays native 1080p sharp!
        self._proc = subprocess.Popen(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgba",
                "-s",
                f"{self._width}x{self._height}",
                "-r",
                str(self._fps),
                "-i",
                "pipe:0",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-crf",
                "14",
                "-pix_fmt",
                "yuv420p",
                str(self._out_mp4),
            ],
            stdin=subprocess.PIPE,
        )
        self._started_at = time.monotonic()
        self._capture_frame()
        self._timer = QTimer(self._mw)
        self._timer.setInterval(int(round(1000 / self._fps)))
        self._timer.timeout.connect(self._capture_frame)
        self._timer.start()

    def _capture_frame(self) -> None:
        from aqt.qt import QImage

        if self._proc is None or self._proc.stdin is None:
            return
        img = self._mw.grab().toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        if img.width() != self._width or img.height() != self._height:
            img = img.scaled(self._width, self._height)
        ptr = img.constBits()
        ptr.setsize(img.sizeInBytes())
        try:
            self._proc.stdin.write(bytes(ptr))
            self._frames += 1
        except BrokenPipeError:
            pass

    def stop(self) -> dict[str, Any]:
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
        if self._proc is not None:
            if self._proc.stdin is not None:
                try:
                    self._proc.stdin.close()
                except OSError:
                    pass
            self._proc.wait(timeout=20)
            self._proc = None
        return {
            "path": str(self._out_mp4),
            "width": self._width,
            "height": self._height,
            "fps": self._fps,
            "frames": self._frames,
            "durationSec": round(self._frames / self._fps, 3),
            "markers": dict(self.markers),
            "targets": dict(self.targets),
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record real Anki Desktop demo clips and DOM targets.")
    parser.add_argument(
        "--only-scene0",
        action="store_true",
        help="Only record scene0_overview and merge it into the existing timeline.json.",
    )
    args = parser.parse_args(argv)

    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)

    if args.only_scene0 and (AUDIO_DIR / "jp_sentence.wav").exists():
        jp_voice_bytes = (AUDIO_DIR / "jp_sentence.wav").read_bytes()
        en_listen_bytes = (AUDIO_DIR / "en_listening.wav").read_bytes()
    else:
        jp_voice_bytes = _synthesize_wav(
            "窓際の席が空いていたら、そこに座りたいんですが。",
            "Kyoko",
            AUDIO_DIR / "jp_sentence.wav",
            rate=165,
        )
        en_listen_bytes = _synthesize_wav(
            "The client's ambiguous reply left the design team unsure whether to ship the prototype on Friday or wait for another review.",
            "Samantha",
            AUDIO_DIR / "en_listening.wav",
            rate=172,
        )
    jp_voice_b64 = base64.b64encode(jp_voice_bytes).decode("ascii")
    assert len(en_listen_bytes) > 100

    base_dir = WORK_DIR / "anki_base"
    os.environ["ANKI_SINGLE_INSTANCE_KEY"] = f"anki-demo-rec-{os.getpid()}"
    decks = _seed_demo_environment(base_dir)

    import aqt
    from aqt import gui_hooks
    from aqt.qt import QPoint, Qt, QTimer

    timeline: dict[str, Any] = {}
    if args.only_scene0 and TIMELINE_JSON.exists():
        timeline = json.loads(TIMELINE_JSON.read_text(encoding="utf-8"))
    state: dict[str, Any] = {"recorder": None}

    def _get_controller() -> Any:
        return getattr(aqt.mw, "_anki_agent_sidebar", None)

    def _sidebar_js(js: str, callback: Any = None) -> None:
        ctrl = _get_controller()
        if ctrl and ctrl._dock:
            if callback is not None:
                ctrl._dock.web.evalWithCallback(js, callback)
            else:
                ctrl._dock.web.eval(js)

    def _probe_sidebar_selector(rec: FrameRecorder, target_name: str, selector_js: str) -> None:
        """Query exact live DOM bounding box in sidebar WebView and map to normalized mw coords."""
        ctrl = _get_controller()
        if not ctrl or not ctrl._dock:
            return
        web = ctrl._dock.web
        origin = web.mapTo(aqt.mw, QPoint(0, 0))
        mw_w = max(1, aqt.mw.width())
        mw_h = max(1, aqt.mw.height())

        js = f"""
        (() => {{
          const el = {selector_js};
          if (!el) return null;
          const r = el.getBoundingClientRect();
          if (r.width <= 0 || r.height <= 0) return null;
          return {{ cx: r.left + r.width / 2, cy: r.top + r.height / 2 }};
        }})()
        """

        def _on_rect(res: Any) -> None:
            if isinstance(res, dict) and "cx" in res and "cy" in res:
                nx = (origin.x() + float(res["cx"])) / mw_w
                ny = (origin.y() + float(res["cy"])) / mw_h
                rec.record_target(target_name, nx, ny)

        web.evalWithCallback(js, _on_rect)

    def _save_png(filename: str) -> None:
        pix = aqt.mw.grab()
        out = SCREENSHOTS_DIR / filename
        pix.save(str(out))
        print(f"SCREENSHOT: {out} ({pix.width()}x{pix.height()})")

    def _start_clip(name: str) -> FrameRecorder:
        rec = FrameRecorder(aqt.mw, CLIPS_DIR / f"{name}.mp4", fps=24)
        rec.start()
        state["recorder"] = rec
        return rec

    def _stop_clip(name: str) -> None:
        rec = state.get("recorder")
        if rec is not None:
            timeline[name] = rec.stop()
            state["recorder"] = None
            print(f"CLIP DONE: {name} -> dur={timeline[name]['durationSec']}s targets={list(timeline[name]['targets'].keys())}")

    def _run_sequence() -> None:
        ctrl = _get_controller()
        assert ctrl is not None

        aqt.mw.resize(1360, 765)
        if ctrl._dock:
            aqt.mw.resizeDocks([ctrl._dock.dock], [490], Qt.Orientation.Horizontal)

        # ---- SCENE 0: Product Overview & Settings Tour (ACP Agents, Templates, Project Workspace/MCP, AGENTS.md) ----
        aqt.mw.col.decks.select(decks["jp"])
        aqt.mw.moveToState("review")

        def s0_start() -> None:
            if ctrl._dock:
                aqt.mw.resizeDocks([ctrl._dock.dock], [490], Qt.Orientation.Horizontal)
            rec = _start_clip("scene0_overview")
            rec.mark("overview_visible")
            _probe_sidebar_selector(rec, "agent_btn", "document.getElementById('agent-select-btn')")
            _probe_sidebar_selector(rec, "settings_btn", "document.getElementById('btn-settings')")

            def s0_open_agents() -> None:
                rec.mark("open_agents")
                _sidebar_js("document.getElementById('agent-select-btn')?.click();")

            def s0_close_agents_and_open_settings() -> None:
                rec.mark("open_settings")
                _sidebar_js(
                    "(() => {"
                    "  const btn = document.getElementById('agent-select-btn');"
                    "  if (btn && btn.getAttribute('aria-expanded') === 'true') btn.click();"
                    "  document.getElementById('btn-settings')?.click();"
                    "})()"
                )

            def s0_probe_tabs() -> None:
                _probe_sidebar_selector(rec, "tab_modes", "document.getElementById('tab-modes')")
                _probe_sidebar_selector(rec, "tab_project", "document.getElementById('tab-project')")
                _probe_sidebar_selector(rec, "tab_prompts", "document.getElementById('tab-prompts')")

            def s0_click_modes() -> None:
                rec.mark("open_modes")
                _sidebar_js("document.getElementById('tab-modes')?.click();")

            def s0_scroll_modes() -> None:
                rec.mark("scroll_modes")
                _sidebar_js(
                    "(() => { const el = document.getElementById('panel-modes'); if (el) el.scrollTo({ top: 190, behavior: 'smooth' }); })()"
                )

            def s0_click_project() -> None:
                rec.mark("open_project")
                _sidebar_js("document.getElementById('tab-project')?.click();")

            def s0_scroll_project() -> None:
                rec.mark("scroll_project")
                _sidebar_js(
                    "(() => { const el = document.getElementById('panel-project'); if (el) el.scrollTo({ top: 340, behavior: 'smooth' }); })()"
                )

            def s0_click_prompts() -> None:
                rec.mark("open_prompts")
                _sidebar_js("document.getElementById('tab-prompts')?.click();")

            def s0_finish() -> None:
                _stop_clip("scene0_overview")
                _sidebar_js("document.getElementById('btn-settings-back')?.click();")
                if args.only_scene0:
                    TIMELINE_JSON.write_text(json.dumps(timeline, indent=2), encoding="utf-8")
                    print(f"TIMELINE UPDATED (scene0_overview): {TIMELINE_JSON}")
                    aqt.mw.close()
                else:
                    QTimer.singleShot(450, s1_start)

            QTimer.singleShot(1100, s0_open_agents)
            QTimer.singleShot(6000, s0_close_agents_and_open_settings)
            QTimer.singleShot(6400, s0_probe_tabs)
            QTimer.singleShot(6900, s0_click_modes)
            QTimer.singleShot(9400, s0_scroll_modes)
            QTimer.singleShot(12800, s0_click_project)
            QTimer.singleShot(14400, s0_scroll_project)
            QTimer.singleShot(17200, s0_click_prompts)
            QTimer.singleShot(21000, s0_finish)

        # ---- SCENE 1: Japanese Immersion (English learner + Voice Input + Audio Card + Diff Apply) ----

        def s1_start() -> None:
            if ctrl._dock:
                aqt.mw.resizeDocks([ctrl._dock.dock], [490], Qt.Orientation.Horizontal)
            rec = _start_clip("scene1_japanese")
            rec.mark("card_visible")
            _probe_sidebar_selector(rec, "voice_btn", "document.getElementById('btn-voice')")
            _probe_sidebar_selector(rec, "send_btn", "document.getElementById('btn-send')")
            _probe_sidebar_selector(rec, "agent_btn", "document.getElementById('agent-select-btn')")

            def s1_click_voice() -> None:
                rec.mark("voice_click")
                # Show realistic live voice recording bar inside sidebar
                ctrl._push_ui_event("audio_record_state", {"recording": True})

            def s1_send_voice() -> None:
                rec.mark("user_voice_sent")
                ctrl._push_ui_event("audio_record_state", {"recording": False})
                ctrl._handle_frontend_command(
                    {
                        "action": "send_prompt",
                        "text": "Check my pronunciation & break down 〜ていたら and 〜たいんですが.",
                        "audio": {
                            "data": jp_voice_b64,
                            "mimeType": "audio/wav",
                            "durationMs": 3600,
                        },
                    }
                )

            def s1_probe_audio_and_patch() -> None:
                _probe_sidebar_selector(rec, "jp_audio_play", "document.querySelector('.msg-audio-clip .audio-clip-play-btn')")
                _probe_sidebar_selector(rec, "apply_patch_btn", "document.querySelector('.msg-proposal .proposal-actions button')")

            def s1_play_jp_marker() -> None:
                rec.mark("jp_audio_play")
                _probe_sidebar_selector(rec, "jp_audio_play", "document.querySelector('.msg-audio-clip .audio-clip-play-btn')")
                _sidebar_js(
                    "(() => { const el = document.querySelector('.msg-audio-clip .audio-clip-play-btn'); if (el) el.classList.add('ring-2', 'ring-primary'); })()"
                )

            def s1_before_apply() -> None:
                _probe_sidebar_selector(rec, "apply_patch_btn", "document.querySelector('.msg-proposal .proposal-actions button')")

            def s1_apply_patch() -> None:
                rec.mark("apply_patch")
                _sidebar_js(
                    "(() => { const btn = document.querySelector('.msg-proposal .proposal-actions button'); if (btn) btn.click(); })()"
                )

            def s1_flip_card() -> None:
                rec.mark("flip_card")
                if aqt.mw.reviewer and aqt.mw.reviewer.card:
                    aqt.mw.reviewer.card.load()
                    if aqt.mw.reviewer.state == "question":
                        aqt.mw.reviewer._showAnswer()
                    else:
                        aqt.mw.reviewer._redraw_current_card()

            def s1_snap_and_next() -> None:
                if hasattr(aqt.mw, "fade_in_webview"):
                    aqt.mw.fade_in_webview()
                _save_png("demo_japanese_immersion.png")
                _save_png("hero_overview.png")
                _stop_clip("scene1_japanese")
                QTimer.singleShot(400, s2_setup)

            QTimer.singleShot(1400, s1_click_voice)
            QTimer.singleShot(2500, s1_send_voice)
            QTimer.singleShot(5200, s1_probe_audio_and_patch)
            QTimer.singleShot(5700, s1_play_jp_marker)
            QTimer.singleShot(8500, s1_before_apply)
            QTimer.singleShot(9000, s1_apply_patch)
            QTimer.singleShot(10400, s1_flip_card)
            QTimer.singleShot(12800, s1_snap_and_next)

        # ---- SCENE 2: English Vocabulary Practice (Chinese UI + AI Listening Quiz + Grammar Quiz) ----
        def s2_setup() -> None:
            _sidebar_js("document.getElementById('btn-reset')?.click();")
            ctrl._handle_frontend_command({"action": "select_mode", "modeId": "en_quiz_coach"})
            ctrl._handle_frontend_command({"action": "set_language", "language": "zh"})
            aqt.mw.col.decks.select(decks["en"])
            aqt.mw.moveToState("review")
            QTimer.singleShot(1200, s2_start)

        def s2_start() -> None:
            rec = _start_clip("scene2_english_quiz")
            rec.mark("card_visible")
            _probe_sidebar_selector(rec, "qa_listening", "document.querySelectorAll('#quick-actions .quick-chip')[0]")
            _probe_sidebar_selector(rec, "qa_grammar", "document.querySelectorAll('#quick-actions .quick-chip')[1]")
            _probe_sidebar_selector(rec, "send_btn", "document.getElementById('btn-send')")

            def s2_click_listening() -> None:
                rec.mark("click_listening_quiz")
                _sidebar_js("document.querySelectorAll('#quick-actions .quick-chip')[0]?.click();")

            def s2_probe_audio() -> None:
                _probe_sidebar_selector(rec, "en_audio_play", "document.querySelector('.msg-audio-clip .audio-clip-play-btn')")
                _probe_sidebar_selector(rec, "transcript_toggle", "document.querySelector('.msg-audio-clip .audio-transcript summary')")

            def s2_listening_audio_cue() -> None:
                rec.mark("en_listening_audio")
                _probe_sidebar_selector(rec, "en_audio_play", "document.querySelector('.msg-audio-clip .audio-clip-play-btn')")

            def s2_answer_b() -> None:
                rec.mark("user_answer_b")
                ctrl._handle_frontend_command({"action": "send_prompt", "text": "B"})

            def s2_probe_transcript() -> None:
                _probe_sidebar_selector(rec, "transcript_toggle", "document.querySelector('.msg-audio-clip .audio-transcript summary')")

            def s2_reveal_transcript() -> None:
                rec.mark("reveal_transcript")
                _sidebar_js(
                    "(() => { const d = document.querySelector('.msg-audio-clip .audio-transcript'); if (d) d.open = true; })()"
                )

            def s2_snap_listening() -> None:
                _save_png("demo_english_listening_quiz.png")

            def s2_click_grammar() -> None:
                rec.mark("click_grammar_quiz")
                _probe_sidebar_selector(rec, "qa_grammar", "document.querySelectorAll('#quick-actions .quick-chip')[1]")
                _sidebar_js("document.querySelectorAll('#quick-actions .quick-chip')[1]?.click();")

            def s2_answer_a() -> None:
                rec.mark("user_answer_a")
                ctrl._handle_frontend_command({"action": "send_prompt", "text": "A"})

            def s2_probe_mastery_and_snap() -> None:
                rec.mark("ai_flip_and_eval")
                _probe_sidebar_selector(rec, "mastery_table", "document.querySelector('.md-table')")
                if hasattr(aqt.mw, "fade_in_webview"):
                    aqt.mw.fade_in_webview()
                _save_png("demo_english_grammar_quiz.png")

            def s2_after_rate() -> None:
                rec.mark("ai_rated_next")
                if hasattr(aqt.mw, "fade_in_webview"):
                    aqt.mw.fade_in_webview()

            def s2_finish() -> None:
                _stop_clip("scene2_english_quiz")
                QTimer.singleShot(400, s3_setup)

            QTimer.singleShot(1400, s2_click_listening)
            QTimer.singleShot(2900, s2_probe_audio)
            QTimer.singleShot(3300, s2_listening_audio_cue)
            QTimer.singleShot(8000, s2_answer_b)
            QTimer.singleShot(9400, s2_probe_transcript)
            QTimer.singleShot(9800, s2_reveal_transcript)
            QTimer.singleShot(10500, s2_snap_listening)
            QTimer.singleShot(11100, s2_click_grammar)
            QTimer.singleShot(13400, s2_answer_a)
            QTimer.singleShot(15500, s2_probe_mastery_and_snap)
            QTimer.singleShot(17400, s2_after_rate)
            QTimer.singleShot(19200, s2_finish)

        # ---- SCENE 3: English Legal Statute Recitation (English UI + Written Recitation + MCP Audit + Auto-Flip) ----
        def s3_setup() -> None:
            _sidebar_js("document.getElementById('btn-reset')?.click();")
            ctrl._handle_frontend_command({"action": "select_mode", "modeId": "statute_recitation"})
            ctrl._handle_frontend_command({"action": "set_language", "language": "en"})
            aqt.mw.col.decks.select(decks["law"])
            aqt.mw.moveToState("review")
            QTimer.singleShot(1200, s3_start)

        def s3_start() -> None:
            rec = _start_clip("scene3_law_statute")
            rec.mark("card_visible")
            _probe_sidebar_selector(rec, "prompt_input", "document.getElementById('prompt-input')")
            _probe_sidebar_selector(rec, "send_btn", "document.getElementById('btn-send')")
            _probe_sidebar_selector(rec, "mode_select", "document.getElementById('mode-select')")

            recitation_text = (
                "The right of the people to be secure in their persons, houses, papers, and effects "
                "against unreasonable searches and seizures shall not be violated, and no warrants shall "
                "issue without probable cause describing the place to be searched."
            )

            def s3_type_recitation() -> None:
                rec.mark("type_recitation")
                escaped = json.dumps(recitation_text)
                _sidebar_js(
                    f"""(() => {{
                        const ta = document.getElementById('prompt-input');
                        if (!ta) return;
                        ta.focus();
                        const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value')?.set;
                        if (setter) setter.call(ta, {escaped});
                        else ta.value = {escaped};
                        ta.dispatchEvent(new Event('input', {{ bubbles: true }}));
                    }})()"""
                )

            def s3_send_recitation() -> None:
                rec.mark("send_click")
                _sidebar_js("document.getElementById('btn-send')?.click();")

            def s3_probe_audit() -> None:
                _probe_sidebar_selector(rec, "audit_table", "document.querySelector('.md-table')")

            def s3_audit_cue() -> None:
                rec.mark("audit_ready")
                _probe_sidebar_selector(rec, "audit_table", "document.querySelector('.md-table')")

            def s3_finish() -> None:
                if hasattr(aqt.mw, "fade_in_webview"):
                    aqt.mw.fade_in_webview()
                _save_png("demo_law_statute_recitation.png")
                _stop_clip("scene3_law_statute")
                TIMELINE_JSON.write_text(json.dumps(timeline, indent=2), encoding="utf-8")
                print(f"TIMELINE SAVED: {TIMELINE_JSON}")
                aqt.mw.close()

            QTimer.singleShot(1100, s3_type_recitation)
            QTimer.singleShot(2500, s3_send_recitation)
            QTimer.singleShot(5200, s3_probe_audit)
            QTimer.singleShot(5800, s3_audit_cue)
            QTimer.singleShot(11600, s3_finish)

        QTimer.singleShot(2000, s0_start)

    def _on_profile_open() -> None:
        QTimer.singleShot(400, _run_sequence)

    gui_hooks.profile_did_open.append(_on_profile_open)
    aqt._run(argv=["anki", "-b", str(base_dir), "-p", "DemoProfile", "-l", "en"], exec=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
