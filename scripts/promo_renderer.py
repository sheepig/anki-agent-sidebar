"""PyQt6 motion renderer and static graphic generator for promo videos.

Handles per-frame Screen Studio-style smooth zoom camera, eased vector mouse
cursor arcs, concentric click ripples, floating step callouts, and static
intro/outro/thumbnail slides.
"""

from __future__ import annotations

import math
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

OUT_W = 1920
OUT_H = 1080


@dataclass(frozen=True)
class CursorWaypoint:
    t: float
    x: float  # normalized [0..1]
    y: float  # normalized [0..1]


@dataclass(frozen=True)
class ClickCue:
    t: float
    x: float
    y: float
    label: str = ""


@dataclass(frozen=True)
class ZoomCue:
    t_in_start: float
    t_hold_start: float
    t_hold_end: float
    t_out_end: float
    scale: float
    fx: float  # normalized focus x
    fy: float  # normalized focus y


@dataclass(frozen=True)
class StepCallout:
    t_start: float
    t_end: float
    step_num: str
    title: str
    subtitle: str


def ease_quint(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def ease_out_cubic(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return 1.0 - (1.0 - u) ** 3


def eval_cursor(t: float, waypoints: list[CursorWaypoint]) -> tuple[float, float]:
    if not waypoints:
        return (0.5, 0.5)
    if t <= waypoints[0].t:
        return (waypoints[0].x, waypoints[0].y)
    if t >= waypoints[-1].t:
        return (waypoints[-1].x, waypoints[-1].y)
    for i in range(len(waypoints) - 1):
        a, b = waypoints[i], waypoints[i + 1]
        if a.t <= t <= b.t:
            span = max(1e-6, b.t - a.t)
            u = ease_quint((t - a.t) / span)
            dx = b.x - a.x
            dy = b.y - a.y
            dist = math.hypot(dx, dy)
            arc = math.sin(math.pi * u) * min(0.025, dist * 0.14)
            nx = a.x + dx * u - (dy / (dist + 1e-6)) * arc * 0.45
            ny = a.y + dy * u + (dx / (dist + 1e-6)) * arc * 0.45
            return (nx, ny)
    return (waypoints[-1].x, waypoints[-1].y)


def eval_camera(t: float, zooms: list[ZoomCue]) -> tuple[float, float, float]:
    """Return (zoom_scale, focus_x, focus_y) at time t."""
    scale = 1.0
    fx = 0.5
    fy = 0.5
    for z in zooms:
        if z.t_in_start <= t <= z.t_out_end:
            if t < z.t_hold_start:
                w = ease_quint((t - z.t_in_start) / max(1e-6, z.t_hold_start - z.t_in_start))
            elif t <= z.t_hold_end:
                w = 1.0
            else:
                w = 1.0 - ease_quint((t - z.t_hold_end) / max(1e-6, z.t_out_end - z.t_hold_end))
            cand_scale = 1.0 + (z.scale - 1.0) * w
            if cand_scale > scale:
                scale = cand_scale
                fx = z.fx
                fy = z.fy
    return (scale, fx, fy)


def ffprobe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


def render_guided_scene(
    *,
    src_mp4: Path,
    src_w: int,
    src_h: int,
    fps: int,
    out_mp4: Path,
    chapter_tag: str,
    chapter_title: str,
    waypoints: list[CursorWaypoint],
    clicks: list[ClickCue],
    zooms: list[ZoomCue],
    callouts: list[StepCallout],
) -> float:
    """Apply smooth zoom camera, vector mouse pointer, click ripples, and step callouts."""
    from PyQt6.QtCore import QPointF, QRectF, Qt
    from PyQt6.QtGui import (
        QColor,
        QFont,
        QGuiApplication,
        QImage,
        QPainter,
        QPainterPath,
        QPen,
        QPolygonF,
        QRadialGradient,
    )

    _app = QGuiApplication.instance() or QGuiApplication(sys.argv)

    def _font(pt: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
        f = QFont("Helvetica Neue", pt)
        f.setWeight(weight)
        f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        return f

    # Authentic crisp macOS arrow cursor polygon (tip at (0, 0), height ~36px)
    cursor_pts = [
        QPointF(0.0, 0.0),
        QPointF(0.0, 32.0),
        QPointF(8.4, 24.4),
        QPointF(14.0, 36.2),
        QPointF(19.2, 33.8),
        QPointF(13.6, 22.0),
        QPointF(24.0, 21.8),
    ]

    decoder = subprocess.Popen(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-i",
            str(src_mp4),
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgba",
            "pipe:1",
        ],
        stdout=subprocess.PIPE,
    )
    encoder = subprocess.Popen(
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
            f"{OUT_W}x{OUT_H}",
            "-r",
            str(fps),
            "-i",
            "pipe:0",
            "-vf",
            "fps=30",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            str(out_mp4),
        ],
        stdin=subprocess.PIPE,
    )
    assert decoder.stdout is not None and encoder.stdin is not None

    frame_bytes = src_w * src_h * 4
    canvas = QImage(OUT_W, OUT_H, QImage.Format.Format_RGBA8888)
    frame_idx = 0

    try:
        while True:
            raw = decoder.stdout.read(frame_bytes)
            if len(raw) < frame_bytes:
                break
            t = frame_idx / fps
            src_img = QImage(raw, src_w, src_h, src_w * 4, QImage.Format.Format_RGBA8888)

            # 1. Compute Screen Studio smooth zoom crop rectangle from 2720x1530 Retina source
            scale, fx, fy = eval_camera(t, zooms)
            crop_w = src_w / scale
            crop_h = src_h / scale
            crop_x = fx * src_w - crop_w / 2.0
            crop_y = fy * src_h - crop_h / 2.0
            crop_x = max(0.0, min(src_w - crop_w, crop_x))
            crop_y = max(0.0, min(src_h - crop_h, crop_y))

            def _to_out(nx: float, ny: float) -> tuple[float, float]:
                ox = (nx * src_w - crop_x) * (OUT_W / crop_w)
                oy = (ny * src_h - crop_y) * (OUT_H / crop_h)
                return (ox, oy)

            p = QPainter(canvas)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

            p.drawImage(
                QRectF(0, 0, OUT_W, OUT_H),
                src_img,
                QRectF(crop_x, crop_y, crop_w, crop_h),
            )

            # 2. Draw click spotlight halo & expanding concentric click ripples
            click_press = 0.0
            for c in clicks:
                dt = t - c.t
                if -0.05 <= dt <= 0.16:
                    click_press = max(click_press, 1.0 - abs(dt - 0.04) / 0.14)
                if 0.0 <= dt <= 0.72:
                    cx, cy = _to_out(c.x, c.y)
                    u = dt / 0.72
                    eu = ease_out_cubic(u)

                    halo_r = 26.0 + 30.0 * eu
                    halo_alpha = int(135 * (1.0 - u))
                    grad = QRadialGradient(QPointF(cx, cy), halo_r)
                    grad.setColorAt(0.0, QColor(59, 130, 246, halo_alpha))
                    grad.setColorAt(0.65, QColor(59, 130, 246, int(halo_alpha * 0.35)))
                    grad.setColorAt(1.0, QColor(59, 130, 246, 0))
                    p.setBrush(grad)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

                    ring_r = 10.0 + 50.0 * eu
                    ring_alpha = int(235 * (1.0 - u))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(QColor(37, 99, 235, ring_alpha), max(1.5, 4.0 * (1.0 - u))))
                    p.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

                    if dt >= 0.08:
                        u2 = min(1.0, (dt - 0.08) / 0.64)
                        r2 = 8.0 + 36.0 * ease_out_cubic(u2)
                        a2 = int(190 * (1.0 - u2))
                        p.setPen(QPen(QColor(96, 165, 250, a2), max(1.0, 2.5 * (1.0 - u2))))
                        p.drawEllipse(QPointF(cx, cy), r2, r2)

            # 3. Draw sleek floating step callout card (or subtle chapter badge when idle)
            active_callout: tuple[StepCallout, float] | None = None
            for co in callouts:
                if co.t_start <= t <= co.t_end:
                    fade_in = min(1.0, (t - co.t_start) / 0.28)
                    fade_out = min(1.0, (co.t_end - t) / 0.28)
                    active_callout = (co, ease_quint(min(fade_in, fade_out)))
                    break

            bx, by, bw, bh = 32, 892, 760, 76
            if active_callout is not None:
                co, alpha_f = active_callout
                p.save()
                p.setOpacity(alpha_f)
                slide_y = (1.0 - alpha_f) * 10.0
                path = QPainterPath()
                path.addRoundedRect(QRectF(bx, by + slide_y, bw, bh), 14, 14)
                p.fillPath(path, QColor(15, 23, 42, 236))
                p.setPen(QPen(QColor(96, 165, 250, 190), 1.8))
                p.drawPath(path)

                sp = QPainterPath()
                sp.addRoundedRect(QRectF(bx + 12, by + slide_y + 17, 52, 42), 9, 9)
                p.fillPath(sp, QColor("#2563eb"))
                p.setPen(QColor("#ffffff"))
                p.setFont(_font(17, QFont.Weight.Bold))
                p.drawText(QRectF(bx + 12, by + slide_y + 17, 52, 42), Qt.AlignmentFlag.AlignCenter, co.step_num)

                p.setPen(QColor("#f8fafc"))
                p.setFont(_font(18, QFont.Weight.Bold))
                p.drawText(
                    QRectF(bx + 76, by + slide_y + 8, bw - 92, 34),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    co.title,
                )

                p.setPen(QColor("#cbd5e1"))
                p.setFont(_font(14, QFont.Weight.Normal))
                p.drawText(
                    QRectF(bx + 76, by + slide_y + 44, bw - 92, 24),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    co.subtitle,
                )
                p.restore()
            elif t >= 0.2:
                p.save()
                p.setOpacity(min(1.0, (t - 0.2) / 0.3))
                path = QPainterPath()
                path.addRoundedRect(QRectF(bx, by + 10, 540, 58), 13, 13)
                p.fillPath(path, QColor(15, 23, 42, 220))
                p.setPen(QPen(QColor(96, 165, 250, 135), 1.4))
                p.drawPath(path)
                sp = QPainterPath()
                sp.addRoundedRect(QRectF(bx + 10, by + 21, 44, 36), 8, 8)
                p.fillPath(sp, QColor("#2563eb"))
                p.setPen(QColor("#ffffff"))
                p.setFont(_font(16, QFont.Weight.Bold))
                p.drawText(QRectF(bx + 10, by + 21, 44, 36), Qt.AlignmentFlag.AlignCenter, chapter_tag)
                p.setPen(QColor("#f8fafc"))
                p.setFont(_font(18, QFont.Weight.DemiBold))
                p.drawText(
                    QRectF(bx + 66, by + 21, 460, 36),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    chapter_title,
                )
                p.restore()

            # 4. Draw crisp macOS vector mouse cursor arrow (always on top!)
            cur_nx, cur_ny = eval_cursor(t, waypoints)
            mx, my = _to_out(cur_nx, cur_ny)
            c_scale = (1.0 - 0.14 * max(0.0, click_press)) * (1.05 + 0.18 * (scale - 1.0))

            p.save()
            p.translate(mx, my)
            p.scale(c_scale, c_scale)
            poly = QPolygonF(cursor_pts)

            p.save()
            p.translate(2.2, 3.2)
            p.setBrush(QColor(0, 0, 0, 95))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon(poly)
            p.restore()

            p.setBrush(QColor("#0f172a"))
            p.setPen(
                QPen(
                    QColor("#ffffff"),
                    2.4,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            p.drawPolygon(poly)
            p.restore()

            p.end()

            ptr = canvas.constBits()
            ptr.setsize(canvas.sizeInBytes())
            encoder.stdin.write(bytes(ptr))
            frame_idx += 1
    finally:
        decoder.stdout.close()
        encoder.stdin.close()
        decoder.wait(timeout=20)
        encoder.wait(timeout=30)

    return ffprobe_duration(out_mp4)


def render_static_graphics(
    graphics_dir: Path,
    *,
    screenshots_dir: Path,
    thumbnail_png: Path,
) -> dict[str, Path]:
    """Render intro slide, outro slide, and YouTube thumbnail with PyQt6."""
    from PyQt6.QtCore import QRectF, Qt
    from PyQt6.QtGui import (
        QColor,
        QFont,
        QGuiApplication,
        QImage,
        QLinearGradient,
        QPainter,
        QPainterPath,
        QPen,
        QRadialGradient,
    )

    graphics_dir.mkdir(parents=True, exist_ok=True)
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv)

    def _font(pt: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
        f = QFont("Helvetica Neue", pt)
        f.setWeight(weight)
        f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        return f

    def _draw_bg(p: QPainter, w: int, h: int) -> None:
        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0.0, QColor("#0b1120"))
        grad.setColorAt(0.5, QColor("#111c3a"))
        grad.setColorAt(1.0, QColor("#0f172a"))
        p.fillRect(0, 0, w, h, grad)

        g1 = QRadialGradient(w * 0.22, h * 0.22, w * 0.45)
        g1.setColorAt(0.0, QColor(59, 130, 246, 65))
        g1.setColorAt(1.0, QColor(59, 130, 246, 0))
        p.fillRect(0, 0, w, h, g1)

        g2 = QRadialGradient(w * 0.82, h * 0.78, w * 0.4)
        g2.setColorAt(0.0, QColor(16, 185, 129, 45))
        g2.setColorAt(1.0, QColor(16, 185, 129, 0))
        p.fillRect(0, 0, w, h, g2)

    def _draw_pill(
        p: QPainter,
        x: float,
        y: float,
        w: float,
        h: float,
        text: str,
        *,
        bg: QColor,
        border: QColor,
        fg: QColor,
        font_pt: int = 18,
    ) -> None:
        path = QPainterPath()
        path.addRoundedRect(QRectF(x, y, w, h), h / 2.0, h / 2.0)
        p.fillPath(path, bg)
        p.setPen(QPen(border, 1.5))
        p.drawPath(path)
        p.setPen(fg)
        p.setFont(_font(font_pt, QFont.Weight.DemiBold))
        p.drawText(QRectF(x, y, w, h), Qt.AlignmentFlag.AlignCenter, text)

    # Intro slide
    intro_img = QImage(1920, 1080, QImage.Format.Format_RGBA8888)
    p = QPainter(intro_img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    _draw_bg(p, 1920, 1080)
    _draw_pill(
        p,
        720,
        245,
        480,
        48,
        "STEP-BY-STEP WALKTHROUGH · ANKI DESKTOP",
        bg=QColor(37, 99, 235, 45),
        border=QColor(96, 165, 250, 150),
        fg=QColor("#93c5fd"),
        font_pt=15,
    )
    p.setPen(QColor("#f8fafc"))
    p.setFont(_font(78, QFont.Weight.Bold))
    p.drawText(QRectF(120, 325, 1680, 120), Qt.AlignmentFlag.AlignCenter, "Anki Agent Sidebar")
    p.setPen(QColor("#60a5fa"))
    p.setFont(_font(34, QFont.Weight.DemiBold))
    p.drawText(
        QRectF(160, 455, 1600, 60),
        Qt.AlignmentFlag.AlignCenter,
        "Multimodal AI Study Partner Inside Anki — Powered by ACP & Magpie",
    )
    p.setPen(QColor("#cbd5e1"))
    p.setFont(_font(24, QFont.Weight.Normal))
    p.drawText(
        QRectF(200, 535, 1520, 90),
        Qt.AlignmentFlag.AlignCenter,
        "Voice Input · Audio Listening Quizzes · 14 Anki MCP Tools · Safe Diff + Undo",
    )
    pills = ["16+ ACP Agents", "Magpie Gateway", "Voice & Audio", "Safe Card Diffs", "20 Languages"]
    pill_w, gap = 270, 20
    start_x = (1920 - (len(pills) * pill_w + (len(pills) - 1) * gap)) / 2.0
    for idx, label in enumerate(pills):
        _draw_pill(
            p,
            start_x + idx * (pill_w + gap),
            690,
            pill_w,
            56,
            label,
            bg=QColor(255, 255, 255, 18),
            border=QColor(148, 163, 184, 80),
            fg=QColor("#f1f5f9"),
            font_pt=18,
        )
    p.end()
    intro_path = graphics_dir / "intro.png"
    intro_img.save(str(intro_path))

    # Outro slide
    outro_img = QImage(1920, 1080, QImage.Format.Format_RGBA8888)
    p = QPainter(outro_img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    _draw_bg(p, 1920, 1080)
    p.setPen(QColor("#f8fafc"))
    p.setFont(_font(64, QFont.Weight.Bold))
    p.drawText(QRectF(120, 210, 1680, 95), Qt.AlignmentFlag.AlignCenter, "Study Smarter with Any ACP Agent")
    p.setPen(QColor("#94a3b8"))
    p.setFont(_font(25, QFont.Weight.Normal))
    p.drawText(
        QRectF(140, 315, 1640, 60),
        Qt.AlignmentFlag.AlignCenter,
        "Claude Code · Codex · Gemini CLI · Magpie · OpenCode · Copilot · Cursor · Qwen · Kimi",
    )
    cards = [
        ("Voice & Audio", "ACP audio input + built-in Anki TTS listening drills with hidden transcripts"),
        ("14 Anki MCP Tools", "Read live cards, revlog history, flip/rate cards, and edit safely with Undo"),
        ("20 Languages", "Full UI localization & multilingual study workflows out of the box"),
    ]
    cw, cg = 470, 40
    cx0 = (1920 - (3 * cw + 2 * cg)) / 2.0
    for idx, (title, desc) in enumerate(cards):
        rx, ry = cx0 + idx * (cw + cg), 445
        path = QPainterPath()
        path.addRoundedRect(QRectF(rx, ry, cw, 220), 20, 20)
        p.fillPath(path, QColor(255, 255, 255, 16))
        p.setPen(QPen(QColor(148, 163, 184, 70), 1.5))
        p.drawPath(path)
        p.setPen(QColor("#60a5fa"))
        p.setFont(_font(26, QFont.Weight.Bold))
        p.drawText(QRectF(rx + 28, ry + 32, cw - 56, 44), Qt.AlignmentFlag.AlignLeft, title)
        p.setPen(QColor("#e2e8f0"))
        p.setFont(_font(20, QFont.Weight.Normal))
        p.drawText(QRectF(rx + 28, ry + 92, cw - 56, 110), Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, desc)
    _draw_pill(
        p,
        620,
        755,
        680,
        68,
        "Anki Agent Sidebar (ACP)  ·  github.com",
        bg=QColor(37, 99, 235, 220),
        border=QColor(147, 197, 253, 200),
        fg=QColor("#ffffff"),
        font_pt=24,
    )
    p.end()
    outro_path = graphics_dir / "outro.png"
    outro_img.save(str(outro_path))

    # YouTube Thumbnail (1280x720)
    thumb = QImage(1280, 720, QImage.Format.Format_RGBA8888)
    p = QPainter(thumb)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    _draw_bg(p, 1280, 720)
    hero_src = QImage(str(screenshots_dir / "hero_overview.png"))
    if not hero_src.isNull():
        scaled_hero = hero_src.scaled(
            840,
            473,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        rx, ry = 410, 124
        sp = QPainterPath()
        sp.addRoundedRect(QRectF(rx - 6, ry - 6, scaled_hero.width() + 12, scaled_hero.height() + 12), 18, 18)
        p.fillPath(sp, QColor(0, 0, 0, 120))
        cp = QPainterPath()
        cp.addRoundedRect(QRectF(rx, ry, scaled_hero.width(), scaled_hero.height()), 14, 14)
        p.save()
        p.setClipPath(cp)
        p.drawImage(rx, ry, scaled_hero)
        p.restore()
        p.setPen(QPen(QColor(148, 163, 184, 130), 2.0))
        p.drawPath(cp)

    _draw_pill(
        p,
        46,
        130,
        246,
        38,
        "ANKI + ACP AI AGENTS",
        bg=QColor(37, 99, 235, 220),
        border=QColor(147, 197, 253, 200),
        fg=QColor("#ffffff"),
        font_pt=13,
    )
    p.setPen(QColor("#f8fafc"))
    p.setFont(_font(46, QFont.Weight.Bold))
    p.drawText(QRectF(46, 188, 345, 180), Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, "Anki Agent\nSidebar")
    p.setPen(QColor("#93c5fd"))
    p.setFont(_font(19, QFont.Weight.DemiBold))
    p.drawText(
        QRectF(46, 355, 345, 130),
        Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
        "Voice Input & Audio Quizzes\nSafe Card Diffs + Undo\n14 MCP Tools · 20 Languages",
    )
    p.setPen(QColor("#cbd5e1"))
    p.setFont(_font(16, QFont.Weight.Normal))
    p.drawText(
        QRectF(46, 515, 345, 90),
        Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
        "Claude Code · Codex · Gemini CLI\nMagpie · OpenCode · Copilot & more",
    )
    p.end()
    thumb.save(str(thumbnail_png))

    return {"intro": intro_path, "outro": outro_path}
