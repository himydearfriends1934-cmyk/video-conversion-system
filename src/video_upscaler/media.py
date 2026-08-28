from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class MediaInfo:
    width: int
    height: int
    duration: float
    fps: float


def probe_video(ffprobe: str, input_path: str) -> MediaInfo:
    command = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,r_frame_rate:format=duration",
        "-of",
        "json",
        input_path,
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "无法读取视频信息")

    payload = json.loads(result.stdout)
    stream = (payload.get("streams") or [{}])[0]
    format_data = payload.get("format") or {}
    rate = stream.get("r_frame_rate", "0/1")
    try:
        fps = float(Fraction(rate))
    except (ValueError, ZeroDivisionError):
        fps = 0.0
    return MediaInfo(
        width=int(stream.get("width") or 0),
        height=int(stream.get("height") or 0),
        duration=float(format_data.get("duration") or 0),
        fps=fps,
    )

