#!/usr/bin/env python3
"""Screen Studio-style guided promo video, thumbnail, and README GIF assembler.

Takes the full-Retina (2720x1530) recordings and exact DOM button coordinates from
scripts/record_demos.py, and orchestrates per-frame guided interactions via
scripts/promo_renderer.py:
  - Smooth quintic-eased camera zoom-ins (1.0x -> 1.38x) focused on each action
  - Authentic vector mouse cursor gliding naturally along eased arcs to exact button centers
  - Concentric blue click ripples, press micro-scale, and subtle tactile UI click SFX
  - Clean floating step callout pills + chapter header badges
  - Synced narration, real in-app Japanese/English/Law speech clips, and soft ambient music

Outputs:
  - docs/media/anki_agent_sidebar_promo_youtube.mp4  (1920x1080 30fps H.264 + AAC)
  - docs/media/youtube_thumbnail.png                (1280x720 YouTube cover)
  - docs/media/previews/demo_*.gif                  (guided GitHub README animations)
"""

from __future__ import annotations

import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from promo_renderer import (  # noqa: E402
    ClickCue,
    CursorWaypoint,
    StepCallout,
    ZoomCue,
    ffprobe_duration,
    render_guided_scene,
    render_static_graphics,
)

REPO_ROOT = SCRIPTS_DIR.parent
WORK_DIR = Path(
    os.environ.get(
        "ANKI_DEMO_WORK_DIR",
        str(Path(tempfile.gettempdir()) / "anki_agent_sidebar_demo_capture"),
    )
)
AUDIO_DIR = WORK_DIR / "audio"
BUILD_DIR = WORK_DIR / "promo_build"
TIMELINE_JSON = WORK_DIR / "timeline.json"

MEDIA_DIR = REPO_ROOT / "docs" / "media"
SCREENSHOTS_DIR = MEDIA_DIR / "screenshots"
PREVIEWS_DIR = MEDIA_DIR / "previews"
YOUTUBE_MP4 = MEDIA_DIR / "anki_agent_sidebar_promo_youtube.mp4"
THUMBNAIL_PNG = MEDIA_DIR / "youtube_thumbnail.png"


def _run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def _say_wav(text: str, voice: str, out_wav: Path, *, rate: int = 178) -> float:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_aiff = out_wav.with_suffix(".aiff")
    _run(["say", "-v", voice, "-r", str(rate), "-o", str(tmp_aiff), text])
    _run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(tmp_aiff),
            "-af",
            "highpass=f=85,lowpass=f=11000,loudnorm=I=-16:TP=-1.5:LRA=11",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ]
    )
    tmp_aiff.unlink(missing_ok=True)
    return ffprobe_duration(out_wav)


def _normalize_clip_audio(src_wav: Path, dst_wav: Path) -> float:
    _run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(src_wav),
            "-af",
            "highpass=f=80,loudnorm=I=-15:TP=-1.5:LRA=11",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(dst_wav),
        ]
    )
    return ffprobe_duration(dst_wav)


def _generate_ui_click_wav(out_wav: Path) -> None:
    """Synthesize a crisp, gentle macOS-style tactile UI click sound (26ms)."""
    sr = 48000
    n = int(sr * 0.026)
    buf = bytearray()
    for i in range(n):
        t = i / sr
        env = math.exp(-t * 210.0)
        sig = (
            0.55 * math.sin(2.0 * math.pi * 1450.0 * t)
            + 0.35 * math.sin(2.0 * math.pi * 720.0 * t)
            + 0.15 * math.sin(2.0 * math.pi * 2800.0 * t)
        ) * env * 0.42
        val = max(-32767, min(32767, int(sig * 32767)))
        buf.extend(struct.pack("<hh", val, val))
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(buf))


def _generate_ambient_pad(out_wav: Path, duration_s: float) -> None:
    """Synthesize a warm, gentle, copyright-free ambient chord bed."""
    sr = 48000
    total_samples = int(sr * duration_s)
    chords = [
        [130.81, 196.00, 246.94, 293.66, 329.63],
        [110.00, 164.81, 196.00, 246.94, 261.63],
        [87.31, 130.81, 164.81, 196.00, 220.00],
        [98.00, 146.83, 196.00, 246.94, 329.63],
    ]
    chord_len = 4.0
    buf = bytearray()
    for i in range(total_samples):
        t = i / sr
        c_idx = int(t // chord_len) % len(chords)
        local_t = t % chord_len
        env = min(1.0, local_t / 0.45) * min(1.0, (chord_len - local_t) / 0.45)
        g_env = min(1.0, t / 1.5) * min(1.0, (duration_s - t) / 2.0)
        amp = 0.030 * env * g_env
        sample = 0.0
        for idx, freq in enumerate(chords[c_idx]):
            w = 2.0 * math.pi * freq * t
            detune = 1.0 + (idx - 2) * 0.0006
            sample += 0.75 * math.sin(w * detune) + 0.25 * math.sin(2.0 * w)
        sample *= amp / len(chords[c_idx])
        l_val = max(-1.0, min(1.0, sample * (1.0 + 0.06 * math.sin(0.5 * t))))
        r_val = max(-1.0, min(1.0, sample * (1.0 - 0.06 * math.sin(0.5 * t))))
        buf.extend(struct.pack("<hh", int(l_val * 32767), int(r_val * 32767)))

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(buf))


def _make_static_segment(img_path: Path, duration_s: float, out_mp4: Path) -> None:
    _run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-loop",
            "1",
            "-i",
            str(img_path),
            "-vf",
            f"scale=1920:1080,zoompan=z='min(zoom+0.0007,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={int(duration_s * 30)}:s=1920x1080:fps=30,format=yuv420p",
            "-t",
            f"{duration_s:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            str(out_mp4),
        ]
    )


def _export_github_gif(src_mp4: Path, out_gif: Path, *, width: int = 860, fps: int = 10) -> None:
    out_gif.parent.mkdir(parents=True, exist_ok=True)
    palette = out_gif.with_suffix(".palette.png")
    _run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(src_mp4),
            "-vf",
            f"fps={fps},scale={width}:-1:flags=lanczos,palettegen=max_colors=128:stats_mode=diff",
            str(palette),
        ]
    )
    _run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(src_mp4),
            "-i",
            str(palette),
            "-lavfi",
            f"fps={fps},scale={width}:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=3",
            str(out_gif),
        ]
    )
    palette.unlink(missing_ok=True)


def _optimize_readme_screenshots() -> None:
    for png in sorted(SCREENSHOTS_DIR.glob("*.png")):
        tmp = png.with_suffix(".opt.png")
        _run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(png),
                "-vf",
                "scale=1600:900:flags=lanczos",
                "-compression_level",
                "9",
                str(tmp),
            ]
        )
        tmp.replace(png)


def _pt(scene_info: dict[str, Any], key: str, default: tuple[float, float]) -> tuple[float, float]:
    t = scene_info.get("targets", {}).get(key)
    if isinstance(t, dict) and "x" in t and "y" in t:
        return (float(t["x"]), float(t["y"]))
    return default


def main() -> int:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    timeline = json.loads(TIMELINE_JSON.read_text(encoding="utf-8"))
    graphics = render_static_graphics(
        BUILD_DIR / "graphics",
        screenshots_dir=SCREENSHOTS_DIR,
        thumbnail_png=THUMBNAIL_PNG,
    )

    intro_dur = 4.6
    outro_dur = 5.4
    seg_intro = BUILD_DIR / "seg_intro.mp4"
    seg_s1 = BUILD_DIR / "seg_s1_guided.mp4"
    seg_s2 = BUILD_DIR / "seg_s2_guided.mp4"
    seg_s3 = BUILD_DIR / "seg_s3_guided.mp4"
    seg_outro = BUILD_DIR / "seg_outro.mp4"
    _make_static_segment(graphics["intro"], intro_dur, seg_intro)
    _make_static_segment(graphics["outro"], outro_dur, seg_outro)

    # ---- Build Guided Scene 1: Japanese Immersion ----
    s1 = timeline["scene1_japanese"]
    s1m = s1["markers"]
    s1_voice = _pt(s1, "voice_btn", (0.939, 0.976))
    s1_play = _pt(s1, "jp_audio_play", (0.677, 0.232))
    s1_apply = _pt(s1, "apply_patch_btn", (0.687, 0.529))

    s1_clicks = [
        ClickCue(s1m["voice_click"], s1_voice[0], s1_voice[1], "Voice"),
        ClickCue(s1m["jp_audio_play"], s1_play[0], s1_play[1], "Play"),
        ClickCue(s1m["apply_patch"], s1_apply[0], s1_apply[1], "Apply"),
    ]
    s1_waypoints = [
        CursorWaypoint(0.0, 0.48, 0.45),
        CursorWaypoint(0.45, 0.62, 0.68),
        CursorWaypoint(s1m["voice_click"] - 0.12, s1_voice[0], s1_voice[1]),
        CursorWaypoint(s1m["user_voice_sent"] + 0.4, s1_voice[0], s1_voice[1]),
        CursorWaypoint(s1m["jp_audio_play"] - 0.3, s1_play[0], s1_play[1]),
        CursorWaypoint(s1m["jp_audio_play"] + 1.5, s1_play[0], s1_play[1]),
        CursorWaypoint(s1m["apply_patch"] - 0.35, s1_apply[0], s1_apply[1]),
        CursorWaypoint(s1m["apply_patch"] + 0.55, s1_apply[0], s1_apply[1]),
        CursorWaypoint(s1m["flip_card"] + 0.8, 0.36, 0.72),
    ]
    s1_zooms = [
        ZoomCue(s1m["voice_click"] - 0.45, s1m["voice_click"] - 0.05, s1m["user_voice_sent"] + 0.4, s1m["user_voice_sent"] + 1.0, 1.38, 0.85, 0.90),
        ZoomCue(s1m["jp_audio_play"] - 0.45, s1m["jp_audio_play"] - 0.05, s1m["jp_audio_play"] + 1.4, s1m["jp_audio_play"] + 2.0, 1.32, 0.80, 0.30),
        ZoomCue(s1m["apply_patch"] - 0.5, s1m["apply_patch"] - 0.08, s1m["apply_patch"] + 0.8, s1m["flip_card"] + 0.35, 1.38, 0.79, 0.47),
    ]
    s1_callouts = [
        StepCallout(s1m["voice_click"] - 0.5, s1m["user_voice_sent"] + 0.9, "1/3", "Click Mic · Speak Japanese (ACP Voice)", "Record voice directly in the sidebar when supported by the ACP agent"),
        StepCallout(s1m["jp_audio_play"] - 0.5, s1m["jp_audio_play"] + 2.1, "2/3", "Click Play · Shadow Natural Japanese", "Anki native TTS audio card with 0.8x / 1x / 1.2x speed controls"),
        StepCallout(s1m["apply_patch"] - 0.5, s1["durationSec"] - 0.3, "3/3", "Click Apply to Card · Safe Diff + Undo", "Preview field changes & tags before updating Anki (Cmd+Z / Ctrl+Z)"),
    ]
    d1 = render_guided_scene(
        src_mp4=Path(s1["path"]),
        src_w=int(s1["width"]),
        src_h=int(s1["height"]),
        fps=int(s1["fps"]),
        out_mp4=seg_s1,
        chapter_tag="01",
        chapter_title="Japanese Immersion · English Learner",
        waypoints=s1_waypoints,
        clicks=s1_clicks,
        zooms=s1_zooms,
        callouts=s1_callouts,
    )

    # ---- Build Guided Scene 2: Blind English Vocab Quizzes + AI Flip & Rating (Chinese UI) ----
    s2 = timeline["scene2_english_quiz"]
    s2m = s2["markers"]
    s2_listen_btn = _pt(s2, "qa_listening", (0.674, 0.858))
    s2_play = _pt(s2, "en_audio_play", (0.677, 0.366))
    s2_send = _pt(s2, "send_btn", (0.975, 0.977))
    s2_trans_raw = _pt(s2, "transcript_toggle", (0.820, 0.309))
    s2_trans = (s2_play[0] + 0.005, s2_trans_raw[1])
    s2_gram_btn = _pt(s2, "qa_grammar", (0.735, 0.858))
    s2_mastery = _pt(s2, "mastery_table", (0.820, 0.560))

    s2_clicks = [
        ClickCue(s2m["click_listening_quiz"], s2_listen_btn[0], s2_listen_btn[1], "出听力题"),
        ClickCue(s2m["en_listening_audio"], s2_play[0], s2_play[1], "播放"),
        ClickCue(s2m["user_answer_b"], s2_send[0], s2_send[1], "发送"),
        ClickCue(s2m["reveal_transcript"], s2_trans[0], s2_trans[1], "查看原文"),
        ClickCue(s2m["click_grammar_quiz"], s2_gram_btn[0], s2_gram_btn[1], "出语法题"),
        ClickCue(s2m["user_answer_a"], s2_send[0], s2_send[1], "发送"),
    ]
    s2_waypoints = [
        CursorWaypoint(0.0, 0.35, 0.38),
        CursorWaypoint(s2m["click_listening_quiz"] - 0.15, s2_listen_btn[0], s2_listen_btn[1]),
        CursorWaypoint(s2m["click_listening_quiz"] + 0.45, s2_listen_btn[0], s2_listen_btn[1]),
        CursorWaypoint(s2m["en_listening_audio"] - 0.2, s2_play[0], s2_play[1]),
        CursorWaypoint(s2m["en_listening_audio"] + 2.2, s2_play[0], s2_play[1]),
        CursorWaypoint(s2m["user_answer_b"] - 0.25, s2_send[0], s2_send[1]),
        CursorWaypoint(s2m["user_answer_b"] + 0.4, s2_send[0], s2_send[1]),
        CursorWaypoint(s2m["reveal_transcript"] - 0.25, s2_trans[0], s2_trans[1]),
        CursorWaypoint(s2m["reveal_transcript"] + 0.4, s2_trans[0], s2_trans[1]),
        CursorWaypoint(s2m["click_grammar_quiz"] - 0.25, s2_gram_btn[0], s2_gram_btn[1]),
        CursorWaypoint(s2m["click_grammar_quiz"] + 0.45, s2_gram_btn[0], s2_gram_btn[1]),
        CursorWaypoint(s2m["user_answer_a"] - 0.25, s2_send[0], s2_send[1]),
        CursorWaypoint(s2m["user_answer_a"] + 0.45, s2_send[0], s2_send[1]),
        CursorWaypoint(s2m["ai_flip_and_eval"] - 0.1, s2_mastery[0], s2_mastery[1]),
        CursorWaypoint(s2m["ai_rated_next"] - 0.2, 0.36, 0.46),
        CursorWaypoint(s2["durationSec"] - 0.3, 0.36, 0.46),
    ]
    s2_zooms = [
        ZoomCue(s2m["click_listening_quiz"] - 0.4, s2m["click_listening_quiz"] - 0.08, s2m["click_listening_quiz"] + 0.55, s2m["click_listening_quiz"] + 1.0, 1.38, 0.76, 0.86),
        ZoomCue(s2m["en_listening_audio"] - 0.35, s2m["en_listening_audio"] - 0.05, s2m["en_listening_audio"] + 1.9, s2m["en_listening_audio"] + 2.5, 1.32, 0.80, 0.42),
        ZoomCue(s2m["reveal_transcript"] - 0.35, s2m["reveal_transcript"] - 0.05, s2m["reveal_transcript"] + 0.55, s2m["reveal_transcript"] + 0.9, 1.34, 0.81, 0.36),
        ZoomCue(s2m["click_grammar_quiz"] - 0.3, s2m["click_grammar_quiz"] - 0.05, s2m["user_answer_a"] + 0.3, s2m["user_answer_a"] + 0.85, 1.30, 0.79, 0.75),
    ]
    s2_callouts = [
        StepCallout(s2m["click_listening_quiz"] - 0.45, s2m["click_listening_quiz"] + 1.0, "1/5", "Blind Front · Click「出听力题」", "Card hides the word & meaning — AI generates a spoiler-free listening quiz"),
        StepCallout(s2m["en_listening_audio"] - 0.4, s2m["en_listening_audio"] + 3.0, "2/5", "Click「播放」· Listen with Hidden Script", "Card stays unflipped and transcript stays collapsed until you answer"),
        StepCallout(s2m["reveal_transcript"] - 0.4, s2m["click_grammar_quiz"] - 0.35, "3/5", "Click「查看原文」· Check Spoken Script", "Instant grading in Chinese while keeping the target card hidden"),
        StepCallout(s2m["click_grammar_quiz"] - 0.35, s2m["user_answer_a"] + 0.65, "4/5", "Click「出语法题」· Confusable Word Quiz", "Answer A before flipping — AI tests both listening & grammar mastery"),
        StepCallout(s2m["ai_flip_and_eval"] - 0.8, s2["durationSec"] - 0.2, "5/5", "AI Evaluates Mastery · Auto-Flip & Rate Good", "MCP flips to reveal the answer, then rates Good (3) & advances"),
    ]
    d2 = render_guided_scene(
        src_mp4=Path(s2["path"]),
        src_w=int(s2["width"]),
        src_h=int(s2["height"]),
        fps=int(s2["fps"]),
        out_mp4=seg_s2,
        chapter_tag="02",
        chapter_title="Blind English Quizzes · AI Flip & Rating",
        waypoints=s2_waypoints,
        clicks=s2_clicks,
        zooms=s2_zooms,
        callouts=s2_callouts,
    )

    # ---- Build Guided Scene 3: Legal Statute Recitation (Pure Text + MCP Audit + Auto-Flip) ----
    s3 = timeline["scene3_law_statute"]
    s3m = s3["markers"]
    s3_input = _pt(s3, "prompt_input", (0.815, 0.925))
    s3_send = _pt(s3, "send_btn", (0.973, 0.977))
    s3_table = _pt(s3, "audit_table", (0.820, 0.560))

    s3_clicks = [
        ClickCue(s3m["type_recitation"], s3_input[0], s3_input[1], "Composer"),
        ClickCue(s3m["send_click"], s3_send[0], s3_send[1], "Send"),
    ]
    s3_waypoints = [
        CursorWaypoint(0.0, 0.42, 0.36),
        CursorWaypoint(s3m["type_recitation"] - 0.15, s3_input[0], s3_input[1]),
        CursorWaypoint(s3m["type_recitation"] + 0.55, s3_input[0], s3_input[1]),
        CursorWaypoint(s3m["send_click"] - 0.18, s3_send[0], s3_send[1]),
        CursorWaypoint(s3m["send_click"] + 0.5, s3_send[0], s3_send[1]),
        CursorWaypoint(s3m["audit_ready"] - 0.25, s3_table[0], s3_table[1]),
        CursorWaypoint(s3m["audit_ready"] + 2.1, s3_table[0], s3_table[1]),
        CursorWaypoint(s3["durationSec"] - 0.5, 0.36, 0.52),
    ]
    s3_zooms = [
        ZoomCue(s3m["type_recitation"] - 0.4, s3m["type_recitation"] - 0.05, s3m["send_click"] + 0.45, s3m["send_click"] + 1.0, 1.38, 0.85, 0.90),
        ZoomCue(s3m["audit_ready"] - 0.45, s3m["audit_ready"] - 0.05, s3m["audit_ready"] + 2.2, s3m["audit_ready"] + 2.9, 1.34, 0.81, 0.54),
    ]
    s3_callouts = [
        StepCallout(s3m["type_recitation"] - 0.45, s3m["send_click"] + 0.9, "1/3", "Type & Send · Recite Fourth Amendment", "Spoiler-free check while the Anki card stays on the Question side"),
        StepCallout(s3m["audit_ready"] - 0.5, s3m["audit_ready"] + 2.8, "2/3", "Clause-by-Clause Audit via MCP", "Agent reads the hidden card and flags omitted Oath & Particularity wording"),
        StepCallout(s3m["audit_ready"] + 2.9, s3["durationSec"] - 0.3, "3/3", "Auto-Flip via MCP · Compare Side by Side", "Agent calls reviewer_action to flip the card with highlighted statute"),
    ]
    d3 = render_guided_scene(
        src_mp4=Path(s3["path"]),
        src_w=int(s3["width"]),
        src_h=int(s3["height"]),
        fps=int(s3["fps"]),
        out_mp4=seg_s3,
        chapter_tag="03",
        chapter_title="Legal Statute Recitation · English UI",
        waypoints=s3_waypoints,
        clicks=s3_clicks,
        zooms=s3_zooms,
        callouts=s3_callouts,
    )

    # ---- Concatenate with smooth crossfades ----
    xf = 0.5
    off1 = intro_dur - xf
    off2 = off1 + d1 - xf
    off3 = off2 + d2 - xf
    off4 = off3 + d3 - xf
    total_video_dur = off4 + outro_dur

    master_video_silent = BUILD_DIR / "master_guided_silent.mp4"
    filter_xfade = (
        f"[0:v][1:v]xfade=transition=fade:duration={xf}:offset={off1:.3f}[v1];"
        f"[v1][2:v]xfade=transition=fade:duration={xf}:offset={off2:.3f}[v2];"
        f"[v2][3:v]xfade=transition=fade:duration={xf}:offset={off3:.3f}[v3];"
        f"[v3][4:v]xfade=transition=fade:duration={xf}:offset={off4:.3f},format=yuv420p[vout]"
    )
    _run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(seg_intro),
            "-i",
            str(seg_s1),
            "-i",
            str(seg_s2),
            "-i",
            str(seg_s3),
            "-i",
            str(seg_outro),
            "-filter_complex",
            filter_xfade,
            "-map",
            "[vout]",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            str(master_video_silent),
        ]
    )

    # ---- Synthesize narration + tactile click SFX + in-app speech + ambient bed ----
    vo_dir = BUILD_DIR / "vo"
    vo_dir.mkdir(parents=True, exist_ok=True)
    vo_intro = vo_dir / "vo_intro.wav"
    vo_s1_a = vo_dir / "vo_s1_a.wav"
    vo_s1_b = vo_dir / "vo_s1_b.wav"
    vo_s2_a = vo_dir / "vo_s2_a.wav"
    vo_s2_b = vo_dir / "vo_s2_b.wav"
    vo_s2_c = vo_dir / "vo_s2_c.wav"
    vo_s3_a = vo_dir / "vo_s3_a.wav"
    vo_outro = vo_dir / "vo_outro.wav"
    click_wav = vo_dir / "ui_click.wav"
    _generate_ui_click_wav(click_wav)

    _say_wav(
        "Meet Anki Agent Sidebar — a step-by-step look at your multimodal AI study partner inside Anki Desktop.",
        "Samantha",
        vo_intro,
        rate=184,
    )
    _say_wav(
        "Example one: Japanese immersion. Click the microphone to send your voice, then click Play to shadow natural Japanese.",
        "Samantha",
        vo_s1_a,
        rate=188,
    )
    _say_wav(
        "Click Apply to Card to save the grammar note with native Undo.",
        "Samantha",
        vo_s1_b,
        rate=186,
    )
    _say_wav(
        "Example two: blind English vocabulary drills. The card front hides the answer — click Listening Quiz and press Play.",
        "Samantha",
        vo_s2_a,
        rate=192,
    )
    _say_wav(
        "Reply B, inspect the transcript, and take a confusable-word grammar drill.",
        "Samantha",
        vo_s2_b,
        rate=192,
    )
    _say_wav(
        "Then the agent evaluates your holistic mastery, automatically flips the card to reveal the answer, and rates it Good via MCP.",
        "Samantha",
        vo_s2_c,
        rate=192,
    )
    _say_wav(
        "Example three: legal statute recitation. Type the Fourth Amendment from memory for a clause-by-clause audit and automatic card flip via MCP.",
        "Samantha",
        vo_s3_a,
        rate=186,
    )
    _say_wav(
        "Supports sixteen plus ACP agents, Magpie gateway, and twenty languages. Open source for Anki Desktop.",
        "Samantha",
        vo_outro,
        rate=182,
    )

    jp_clip_norm = vo_dir / "jp_clip.wav"
    en_clip_norm = vo_dir / "en_clip.wav"
    _normalize_clip_audio(AUDIO_DIR / "jp_sentence.wav", jp_clip_norm)
    _normalize_clip_audio(AUDIO_DIR / "en_listening.wav", en_clip_norm)

    pad_wav = vo_dir / "ambient_pad.wav"
    _generate_ambient_pad(pad_wav, total_video_dur + 0.5)

    audio_events: list[tuple[Path, float, float]] = [
        (pad_wav, 0.0, 0.82),
        (vo_intro, 0.30, 1.0),
        (vo_s1_a, off1 + 0.25, 1.0),
        (jp_clip_norm, off1 + s1m["jp_audio_play"] + 0.15, 1.0),
        (vo_s1_b, off1 + s1m["apply_patch"] - 0.1, 1.0),
        (vo_s2_a, off2 + 0.15, 1.0),
        (en_clip_norm, off2 + s2m["en_listening_audio"] + 0.20, 1.0),
        (vo_s2_b, off2 + s2m["reveal_transcript"] - 0.15, 1.0),
        (vo_s2_c, off2 + s2m["user_answer_a"] + 0.35, 1.0),
        (vo_s3_a, off3 + 0.25, 1.0),
        (vo_outro, off4 + 0.40, 1.0),
    ]
    for c in s1_clicks:
        audio_events.append((click_wav, off1 + c.t, 0.85))
    for c in s2_clicks:
        audio_events.append((click_wav, off2 + c.t, 0.85))
    for c in s3_clicks:
        audio_events.append((click_wav, off3 + c.t, 0.85))

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(master_video_silent)]
    for path, _, _ in audio_events:
        cmd.extend(["-i", str(path)])

    filter_parts: list[str] = []
    mix_labels: list[str] = []
    for idx, (_path, delay_s, vol) in enumerate(audio_events, start=1):
        delay_ms = max(0, int(round(delay_s * 1000)))
        lbl = f"a{idx}"
        filter_parts.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms},volume={vol}[{lbl}]")
        mix_labels.append(f"[{lbl}]")

    filter_parts.append(
        "".join(mix_labels)
        + f"amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
        + "alimiter=limit=0.92[aout]"
    )
    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "0:v",
            "-map",
            "[aout]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            "-shortest",
            str(YOUTUBE_MP4),
        ]
    )
    _run(cmd)

    # Export guided GitHub README GIF previews (with cursor, zoom, ripples & callouts!)
    _export_github_gif(seg_s1, PREVIEWS_DIR / "demo_japanese.gif")
    _export_github_gif(seg_s2, PREVIEWS_DIR / "demo_english_quiz.gif")
    _export_github_gif(seg_s3, PREVIEWS_DIR / "demo_law_statute.gif")
    _optimize_readme_screenshots()

    final_dur = ffprobe_duration(YOUTUBE_MP4)
    print(f"GUIDED YOUTUBE PROMO READY: {YOUTUBE_MP4} ({final_dur:.2f}s, {YOUTUBE_MP4.stat().st_size / (1024 * 1024):.2f} MB)")
    for p in sorted(PREVIEWS_DIR.glob("*.gif")):
        print(f"GUIDED GIF READY: {p} ({p.stat().st_size / (1024 * 1024):.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
