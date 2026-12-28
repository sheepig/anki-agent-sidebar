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

import argparse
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
    SubtitleCue,
    ZoomCue,
    ffprobe_duration,
    render_guided_scene,
    render_static_graphics,
    write_srt,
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
YOUTUBE_SRT = MEDIA_DIR / "anki_agent_sidebar_promo_youtube.en.srt"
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
            "silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:stop_duration=0.15:stop_threshold=-45dB,highpass=f=85,lowpass=f=11000,loudnorm=I=-16:TP=-1.5:LRA=11",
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


def _validate_non_overlapping_speech(
    speech_tracks: list[tuple[str, Path, float, float]],
    total_dur: float,
    *,
    min_gap_s: float = 0.12,
) -> None:
    ordered = sorted(speech_tracks, key=lambda item: item[2])
    prev_name = ""
    prev_end = -1.0
    for name, path, start_s, _vol in ordered:
        dur = ffprobe_duration(path)
        end_s = start_s + dur
        if prev_end >= 0.0 and start_s < prev_end + min_gap_s:
            raise RuntimeError(
                f"Audio overlap detected: {prev_name} ends at {prev_end:.3f}s, "
                f"but {name} starts at {start_s:.3f}s (gap {start_s - prev_end:.3f}s < {min_gap_s:.2f}s)"
            )
        if end_s > total_dur + 0.05:
            raise RuntimeError(
                f"Audio overrun detected: {name} ends at {end_s:.3f}s > video duration {total_dur:.3f}s"
            )
        prev_name = name
        prev_end = end_s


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


def _build_youtube_subtitles(
    speech_tracks: list[tuple[str, Path, float, float]],
) -> list[SubtitleCue]:
    """Build millisecond-synced English SRT cues directly from the actual spoken audio tracks."""
    spans: dict[str, tuple[float, float]] = {}
    for name, path, start_s, _vol in speech_tracks:
        dur = ffprobe_duration(path)
        spans[name] = (start_s, start_s + dur)

    intro_s, intro_e = spans["vo_intro"]
    s0a_s, s0a_e = spans["vo_s0_a"]
    s0b_s, s0b_e = spans["vo_s0_b"]
    s0c_s, s0c_e = spans["vo_s0_c"]
    s1a_s, s1a_e = spans["vo_s1_a"]
    jp_s, jp_e = spans["jp_clip"]
    s1b_s, s1b_e = spans["vo_s1_b"]
    s2a_s, s2a_e = spans["vo_s2_a"]
    en_s, en_e = spans["en_clip"]
    s2b_s, s2b_e = spans["vo_s2_b"]
    s2c_s, s2c_e = spans["vo_s2_c"]
    s3a_s, s3a_e = spans["vo_s3_a"]
    outro_s, outro_e = spans["vo_outro"]

    s0a_mid = s0a_s + (s0a_e - s0a_s) * 0.34
    s0b_mid = s0b_s + (s0b_e - s0b_s) * 0.50
    s0c_mid = s0c_s + (s0c_e - s0c_s) * 0.45
    s1a_mid = s1a_s + (s1a_e - s1a_s) * 0.32
    en_mid = en_s + (en_e - en_s) * 0.45
    s3a_mid = s3a_s + (s3a_e - s3a_s) * 0.31

    return [
        SubtitleCue(intro_s, intro_e, ("Meet Anki Agent Sidebar — your AI study partner inside Anki.",)),
        SubtitleCue(s0a_s, s0a_mid - 0.03, ("Built on the open ACP protocol,",)),
        SubtitleCue(s0a_mid + 0.03, s0a_e, ("it connects 16+ local AI agents and Magpie right inside Anki.",)),
        SubtitleCue(s0b_s, s0b_mid - 0.03, ("Unlike static flashcards, your agent adapts how you study —",)),
        SubtitleCue(s0b_mid + 0.03, s0b_e, ("creating custom quick-action buttons and updating card notes safely.",)),
        SubtitleCue(s0c_s, s0c_mid - 0.03, ("Because all chats stay in your own agent and deck workspace,",)),
        SubtitleCue(s0c_mid + 0.03, s0c_e, ("it remembers your progress and frequent questions to shape your study plan.",)),
        SubtitleCue(s1a_s, s1a_mid - 0.03, ("Here are three study examples.",)),
        SubtitleCue(s1a_mid + 0.03, s1a_e, ("First, Japanese immersion: speak with the mic, then press Play.",)),
        SubtitleCue(
            jp_s,
            jp_e,
            (
                "[Japanese Card Audio] 窓際の席が空いていたら、そこに座りたいんですが。",
                '("If there\'s a window seat available, I\'d love to sit there.")',
            ),
        ),
        SubtitleCue(s1b_s, s1b_e, ("Apply the diff with native Undo.",)),
        SubtitleCue(s2a_s, s2a_e, ("Next, blind English drills. Click Listening Quiz.",)),
        SubtitleCue(
            en_s,
            en_mid,
            ('[English Card Audio] "The client\'s ambiguous reply left the design team unsure',),
        ),
        SubtitleCue(
            en_mid,
            en_e,
            ('whether to ship the prototype on Friday or wait for another review."',),
        ),
        SubtitleCue(s2b_s, s2b_e, ("Check the transcript, then take a grammar drill.",)),
        SubtitleCue(s2c_s, s2c_e, ("AI checks your history, flips the card, and rates it Good.",)),
        SubtitleCue(s3a_s, s3a_mid - 0.03, ("Finally, legal statute recitation.",)),
        SubtitleCue(
            s3a_mid + 0.03,
            s3a_e,
            (
                "Type the Fourth Amendment from memory for a clause-by-clause audit",
                "and automatic card flip via MCP.",
            ),
        ),
        SubtitleCue(outro_s, outro_e, ("16+ ACP agents, Magpie gateway, and 20 languages — open source.",)),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Anki Agent Sidebar promo video, subtitles, and GIF previews.")
    parser.add_argument(
        "--youtube-only",
        action="store_true",
        help="Only render the subtitled YouTube MP4 and .en.srt without modifying GIFs, thumbnail, or screenshots.",
    )
    args = parser.parse_args(argv)

    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    timeline = json.loads(TIMELINE_JSON.read_text(encoding="utf-8"))
    thumb_target = (BUILD_DIR / "graphics" / "youtube_thumbnail.png") if args.youtube_only else THUMBNAIL_PNG
    graphics = render_static_graphics(
        BUILD_DIR / "graphics",
        screenshots_dir=SCREENSHOTS_DIR,
        thumbnail_png=thumb_target,
    )

    intro_dur = 4.6
    outro_dur = 5.4
    seg_intro = BUILD_DIR / "seg_intro.mp4"
    seg_s0_yt = BUILD_DIR / "seg_s0_yt.mp4"
    seg_s1_yt = BUILD_DIR / "seg_s1_yt.mp4"
    seg_s2_yt = BUILD_DIR / "seg_s2_yt.mp4"
    seg_s3_yt = BUILD_DIR / "seg_s3_yt.mp4"
    seg_outro = BUILD_DIR / "seg_outro.mp4"
    _make_static_segment(graphics["intro"], intro_dur, seg_intro)
    _make_static_segment(graphics["outro"], outro_dur, seg_outro)

    # ---- Build Guided Scene 0: Product Overview & Settings Tour ----
    s0 = timeline["scene0_overview"]
    s0m = s0["markers"]
    s0_agent = _pt(s0, "agent_btn", (0.798, 0.148))
    s0_settings = _pt(s0, "settings_btn", (0.980, 0.060))
    s0_modes = _pt(s0, "tab_modes", (0.940, 0.053))
    s0_project = _pt(s0, "tab_project", (0.720, 0.053))
    s0_prompts = _pt(s0, "tab_prompts", (0.830, 0.053))

    s0_clicks = [
        ClickCue(s0m["open_agents"], s0_agent[0], s0_agent[1], "Agents"),
        ClickCue(s0m["open_settings"], s0_settings[0], s0_settings[1], "Settings"),
        ClickCue(s0m["open_modes"], s0_modes[0], s0_modes[1], "Templates"),
        ClickCue(s0m["open_project"], s0_project[0], s0_project[1], "Project"),
        ClickCue(s0m["open_prompts"], s0_prompts[0], s0_prompts[1], "Prompts"),
    ]
    s0_waypoints = [
        CursorWaypoint(0.0, 0.54, 0.36),
        CursorWaypoint(s0m["open_agents"] - 0.15, s0_agent[0], s0_agent[1]),
        CursorWaypoint(s0m["open_agents"] + 1.8, 0.80, 0.36),
        CursorWaypoint(s0m["open_settings"] - 0.25, s0_settings[0], s0_settings[1]),
        CursorWaypoint(s0m["open_modes"] - 0.12, s0_modes[0], s0_modes[1]),
        CursorWaypoint(s0m["scroll_modes"] + 0.6, 0.82, 0.44),
        CursorWaypoint(s0m["open_project"] - 0.20, s0_project[0], s0_project[1]),
        CursorWaypoint(s0m["scroll_project"] + 0.8, 0.82, 0.54),
        CursorWaypoint(s0m["open_prompts"] - 0.20, s0_prompts[0], s0_prompts[1]),
        CursorWaypoint(s0["durationSec"] - 0.4, 0.82, 0.42),
    ]
    s0_callouts = [
        StepCallout(s0m["open_agents"] - 0.35, s0m["open_settings"] - 0.15, "1/4", "16+ ACP Agents & Magpie", "Connect Claude Code, Codex, Gemini CLI & Magpie gateway right inside Anki.", "ACP Agents & Magpie"),
        StepCallout(s0m["open_modes"] - 0.15, s0m["open_project"] - 0.15, "2/4", "Custom Modes & Quick Actions", "Go beyond static cards — tailor study flows, {{Field}} buttons & safe note edits.", "Custom Quick Actions"),
        StepCallout(s0m["open_project"] - 0.10, s0m["open_prompts"] - 0.15, "3/4", "14 MCP Tools & Deck Workspace", "Read live cards & revlog, auto-flip/rate, and bind each deck to a local folder.", "14 MCP Tools & Deck"),
        StepCallout(s0m["open_prompts"] - 0.10, s0["durationSec"] - 0.20, "4/4", "Persistent Memory & AGENTS.md", "Chats stay in your own agent so it tracks progress & recurring questions.", "Memory & AGENTS.md"),
    ]
    d0 = render_guided_scene(
        src_mp4=Path(s0["path"]),
        src_w=int(s0["width"]),
        src_h=int(s0["height"]),
        fps=int(s0["fps"]),
        out_mp4=seg_s0_yt,
        chapter_tag="00",
        chapter_title="Overview · ACP Agents & Settings",
        compact_chapter_title="Overview & Settings",
        callout_layout="top_left",
        left_panel_width=620,
        left_panel_heading="Why Anki Agent Sidebar?",
        waypoints=s0_waypoints,
        clicks=s0_clicks,
        zooms=[],
        callouts=s0_callouts,
    )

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
        StepCallout(s1m["voice_click"] - 0.5, s1m["user_voice_sent"] + 0.9, "1/3", "Click Mic · Speak Japanese (ACP Voice)", "Record voice directly in the sidebar when supported by the ACP agent", "ACP Voice Input"),
        StepCallout(s1m["jp_audio_play"] - 0.5, s1m["jp_audio_play"] + 2.1, "2/3", "Click Play · Shadow Natural Japanese", "Anki native TTS audio card with 0.8x / 1x / 1.2x speed controls", "TTS Shadowing"),
        StepCallout(s1m["apply_patch"] - 0.5, s1["durationSec"] - 0.3, "3/3", "Click Apply to Card · Safe Diff + Undo", "Preview field changes & tags before updating Anki (Cmd+Z / Ctrl+Z)", "Safe Diff + Undo"),
    ]
    d1 = render_guided_scene(
        src_mp4=Path(s1["path"]),
        src_w=int(s1["width"]),
        src_h=int(s1["height"]),
        fps=int(s1["fps"]),
        out_mp4=seg_s1_yt,
        chapter_tag="01",
        chapter_title="Japanese Immersion · English Learner",
        compact_chapter_title="Japanese Immersion",
        callout_layout="top_left",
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
        StepCallout(s2m["click_listening_quiz"] - 0.45, s2m["click_listening_quiz"] + 1.0, "1/5", "Blind Front · Click「出听力题」", "Card hides the word & meaning — AI generates a spoiler-free listening quiz", "Blind Listening Quiz"),
        StepCallout(s2m["en_listening_audio"] - 0.4, s2m["en_listening_audio"] + 3.0, "2/5", "Click「播放」· Listen with Hidden Script", "Card stays unflipped and transcript stays collapsed until you answer", "Hidden-Script Audio"),
        StepCallout(s2m["reveal_transcript"] - 0.4, s2m["click_grammar_quiz"] - 0.35, "3/5", "Click「查看原文」· Check Spoken Script", "Instant grading in Chinese while keeping the target card hidden", "Reveal Transcript"),
        StepCallout(s2m["click_grammar_quiz"] - 0.35, s2m["user_answer_a"] + 0.65, "4/5", "Click「出语法题」· Confusable Word Quiz", "Answer A before flipping — AI tests both listening & grammar mastery", "Grammar Word Drill"),
        StepCallout(s2m["ai_flip_and_eval"] - 0.8, s2["durationSec"] - 0.2, "5/5", "AI Evaluates Mastery · Auto-Flip & Rate Good", "MCP flips to reveal the answer, then rates Good (3) & advances", "MCP Auto-Flip & Rate"),
    ]
    d2 = render_guided_scene(
        src_mp4=Path(s2["path"]),
        src_w=int(s2["width"]),
        src_h=int(s2["height"]),
        fps=int(s2["fps"]),
        out_mp4=seg_s2_yt,
        chapter_tag="02",
        chapter_title="Blind English Quizzes · AI Flip & Rating",
        compact_chapter_title="Blind Vocab Quizzes",
        callout_layout="top_left",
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
        StepCallout(s3m["type_recitation"] - 0.45, s3m["send_click"] + 0.9, "1/3", "Type & Send · Recite Fourth Amendment", "Spoiler-free check while the Anki card stays on the Question side", "Recite From Memory"),
        StepCallout(s3m["audit_ready"] - 0.5, s3m["audit_ready"] + 2.8, "2/3", "Clause-by-Clause Audit via MCP", "Agent reads the hidden card and flags omitted Oath & Particularity wording", "MCP Clause Audit"),
        StepCallout(s3m["audit_ready"] + 2.9, s3["durationSec"] - 0.3, "3/3", "Auto-Flip via MCP · Compare Side by Side", "Agent calls reviewer_action to flip the card with highlighted statute", "MCP Auto-Flip"),
    ]
    d3 = render_guided_scene(
        src_mp4=Path(s3["path"]),
        src_w=int(s3["width"]),
        src_h=int(s3["height"]),
        fps=int(s3["fps"]),
        out_mp4=seg_s3_yt,
        chapter_tag="03",
        chapter_title="Legal Statute Recitation · English UI",
        compact_chapter_title="Statute Recitation",
        callout_layout="top_left",
        waypoints=s3_waypoints,
        clicks=s3_clicks,
        zooms=s3_zooms,
        callouts=s3_callouts,
    )

    # ---- Concatenate with smooth crossfades ----
    xf = 0.5
    off0 = intro_dur - xf
    off1 = off0 + d0 - xf
    off2 = off1 + d1 - xf
    off3 = off2 + d2 - xf
    off4 = off3 + d3 - xf
    total_video_dur = off4 + outro_dur

    master_video_silent = BUILD_DIR / "master_guided_silent.mp4"
    filter_xfade = (
        f"[0:v][1:v]xfade=transition=fade:duration={xf}:offset={off0:.3f}[v0];"
        f"[v0][2:v]xfade=transition=fade:duration={xf}:offset={off1:.3f}[v1];"
        f"[v1][3:v]xfade=transition=fade:duration={xf}:offset={off2:.3f}[v2];"
        f"[v2][4:v]xfade=transition=fade:duration={xf}:offset={off3:.3f}[v3];"
        f"[v3][5:v]xfade=transition=fade:duration={xf}:offset={off4:.3f},format=yuv420p[vout]"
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
            str(seg_s0_yt),
            "-i",
            str(seg_s1_yt),
            "-i",
            str(seg_s2_yt),
            "-i",
            str(seg_s3_yt),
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
    vo_s0_a = vo_dir / "vo_s0_a.wav"
    vo_s0_b = vo_dir / "vo_s0_b.wav"
    vo_s0_c = vo_dir / "vo_s0_c.wav"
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
        "Meet Anki Agent Sidebar — your AI study partner inside Anki.",
        "Samantha",
        vo_intro,
        rate=192,
    )
    _say_wav(
        "Built on the open ACP protocol, it connects 16-plus local AI agents and Magpie right inside Anki.",
        "Samantha",
        vo_s0_a,
        rate=190,
    )
    _say_wav(
        "Unlike static flashcards, your agent adapts how you study — creating custom quick-action buttons and updating card notes safely.",
        "Samantha",
        vo_s0_b,
        rate=190,
    )
    _say_wav(
        "Because all chats stay in your own agent and deck workspace, it remembers your progress and frequent questions to shape your study plan.",
        "Samantha",
        vo_s0_c,
        rate=190,
    )
    _say_wav(
        "Here are three study examples. First, Japanese immersion: speak with the mic, then press Play.",
        "Samantha",
        vo_s1_a,
        rate=196,
    )
    _say_wav(
        "Apply the diff with native Undo.",
        "Samantha",
        vo_s1_b,
        rate=196,
    )
    _say_wav(
        "Next, blind English drills. Click Listening Quiz.",
        "Samantha",
        vo_s2_a,
        rate=196,
    )
    _say_wav(
        "Check the transcript, then take a grammar drill.",
        "Samantha",
        vo_s2_b,
        rate=194,
    )
    _say_wav(
        "AI checks your history, flips the card, and rates it Good.",
        "Samantha",
        vo_s2_c,
        rate=194,
    )
    _say_wav(
        "Finally, legal statute recitation. Type the Fourth Amendment from memory for a clause-by-clause audit and automatic card flip via MCP.",
        "Samantha",
        vo_s3_a,
        rate=188,
    )
    _say_wav(
        "Sixteen-plus ACP agents, Magpie gateway, and twenty languages — open source.",
        "Samantha",
        vo_outro,
        rate=194,
    )

    jp_clip_norm = vo_dir / "jp_clip.wav"
    en_clip_norm = vo_dir / "en_clip.wav"
    jp_dur = _normalize_clip_audio(AUDIO_DIR / "jp_sentence.wav", jp_clip_norm)
    en_dur = _normalize_clip_audio(AUDIO_DIR / "en_listening.wav", en_clip_norm)

    pad_wav = vo_dir / "ambient_pad.wav"
    _generate_ambient_pad(pad_wav, total_video_dur + 0.5)

    jp_start = off1 + s1m["jp_audio_play"] + 0.15
    jp_end = jp_start + jp_dur
    en_start = off2 + s2m["en_listening_audio"] + 0.20
    en_end = en_start + en_dur

    s0a_dur = ffprobe_duration(vo_s0_a)
    s0b_dur = ffprobe_duration(vo_s0_b)
    s0a_start = off0 + 0.12
    s0b_start = s0a_start + s0a_dur + 0.24
    s0c_start = s0b_start + s0b_dur + 0.24

    speech_tracks: list[tuple[str, Path, float, float]] = [
        ("vo_intro", vo_intro, 0.20, 1.0),
        ("vo_s0_a", vo_s0_a, s0a_start, 1.0),
        ("vo_s0_b", vo_s0_b, s0b_start, 1.0),
        ("vo_s0_c", vo_s0_c, s0c_start, 1.0),
        ("vo_s1_a", vo_s1_a, off1 + 0.25, 1.0),
        ("jp_clip", jp_clip_norm, jp_start, 1.0),
        ("vo_s1_b", vo_s1_b, max(off1 + s1m["flip_card"] + 0.40, jp_end + 0.20), 1.0),
        ("vo_s2_a", vo_s2_a, off2 + 0.12, 1.0),
        ("en_clip", en_clip_norm, en_start, 1.0),
        ("vo_s2_b", vo_s2_b, en_end + 0.28, 1.0),
        ("vo_s2_c", vo_s2_c, max(off2 + s2m["user_answer_a"] + 0.30, en_end + 3.50), 1.0),
        ("vo_s3_a", vo_s3_a, off3 + 0.35, 1.0),
        ("vo_outro", vo_outro, off4 + 0.06, 1.0),
    ]
    _validate_non_overlapping_speech(speech_tracks, total_video_dur)
    subtitles = _build_youtube_subtitles(speech_tracks)
    write_srt(subtitles, YOUTUBE_SRT)

    audio_events: list[tuple[Path, float, float]] = [
        (pad_wav, 0.0, 0.72),
        *[(path, start_s, vol) for _name, path, start_s, vol in speech_tracks],
    ]
    for c in s0_clicks:
        audio_events.append((click_wav, off0 + c.t, 0.85))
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

    if not args.youtube_only:
        # Export guided GitHub README GIF previews with full bottom-left step callouts
        seg_s1_gif = BUILD_DIR / "seg_s1_guided.mp4"
        seg_s2_gif = BUILD_DIR / "seg_s2_guided.mp4"
        seg_s3_gif = BUILD_DIR / "seg_s3_guided.mp4"
        render_guided_scene(
            src_mp4=Path(s1["path"]),
            src_w=int(s1["width"]),
            src_h=int(s1["height"]),
            fps=int(s1["fps"]),
            out_mp4=seg_s1_gif,
            chapter_tag="01",
            chapter_title="Japanese Immersion · English Learner",
            waypoints=s1_waypoints,
            clicks=s1_clicks,
            zooms=s1_zooms,
            callouts=s1_callouts,
        )
        render_guided_scene(
            src_mp4=Path(s2["path"]),
            src_w=int(s2["width"]),
            src_h=int(s2["height"]),
            fps=int(s2["fps"]),
            out_mp4=seg_s2_gif,
            chapter_tag="02",
            chapter_title="Blind English Quizzes · AI Flip & Rating",
            waypoints=s2_waypoints,
            clicks=s2_clicks,
            zooms=s2_zooms,
            callouts=s2_callouts,
        )
        render_guided_scene(
            src_mp4=Path(s3["path"]),
            src_w=int(s3["width"]),
            src_h=int(s3["height"]),
            fps=int(s3["fps"]),
            out_mp4=seg_s3_gif,
            chapter_tag="03",
            chapter_title="Legal Statute Recitation · English UI",
            waypoints=s3_waypoints,
            clicks=s3_clicks,
            zooms=s3_zooms,
            callouts=s3_callouts,
        )
        _export_github_gif(seg_s1_gif, PREVIEWS_DIR / "demo_japanese.gif")
        _export_github_gif(seg_s2_gif, PREVIEWS_DIR / "demo_english_quiz.gif")
        _export_github_gif(seg_s3_gif, PREVIEWS_DIR / "demo_law_statute.gif")
        _optimize_readme_screenshots()

    final_dur = ffprobe_duration(YOUTUBE_MP4)
    print(f"GUIDED YOUTUBE PROMO READY: {YOUTUBE_MP4} ({final_dur:.2f}s, {YOUTUBE_MP4.stat().st_size / (1024 * 1024):.2f} MB)")
    print(f"YOUTUBE SRT READY: {YOUTUBE_SRT} ({len(subtitles)} cues)")
    if not args.youtube_only:
        for p in sorted(PREVIEWS_DIR.glob("*.gif")):
            print(f"GUIDED GIF READY: {p} ({p.stat().st_size / (1024 * 1024):.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
