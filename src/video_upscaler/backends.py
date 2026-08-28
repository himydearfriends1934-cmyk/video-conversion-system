from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import Callable

from .media import MediaInfo, probe_video


ProgressCallback = Callable[[float, str], None]
LogCallback = Callable[[str], None]


@dataclass(frozen=True)
class UpscaleRequest:
    input_path: str
    output_path: str
    target_width: int
    target_height: int
    engine: str
    model: str
    tile_size: int


class UpscalerBackend:
    """Extension point for local, remote, or future cloud processing."""

    name = "base"

    def run(
        self,
        request: UpscaleRequest,
        progress: ProgressCallback,
        log: LogCallback,
        cancel: Event,
    ) -> None:
        raise NotImplementedError


class FrameInterpolationBackend:
    """Reserved interface for a future RIFE frame interpolation backend."""

    name = "frame-interpolation"

    def run(self, input_path: str, output_path: str, target_fps: float) -> None:
        raise NotImplementedError("AI 补帧接口已预留，当前版本暂未启用")


def _run_process(
    command: list[str],
    cancel: Event,
    log: LogCallback,
    *,
    cwd: str | None = None,
) -> None:
    log("$ " + " ".join(_quote_for_log(part) for part in command))
    process = subprocess.Popen(
        command,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    assert process.stdout is not None
    for line in process.stdout:
        if cancel.is_set():
            process.terminate()
            process.wait(timeout=5)
            raise InterruptedError("任务已停止")
        stripped = line.strip()
        if stripped:
            log(stripped)
    return_code = process.wait()
    if cancel.is_set():
        raise InterruptedError("任务已停止")
    if return_code != 0:
        raise RuntimeError(f"外部程序退出码：{return_code}")


def _quote_for_log(value: str) -> str:
    if re.search(r"\s", value):
        return f'"{value}"'
    return value


class FfmpegScaleBackend(UpscalerBackend):
    name = "ffmpeg-scale"

    def __init__(self, ffmpeg_path: str, ffprobe_path: str) -> None:
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path

    def run(
        self,
        request: UpscaleRequest,
        progress: ProgressCallback,
        log: LogCallback,
        cancel: Event,
    ) -> None:
        info = probe_video(self.ffprobe_path, request.input_path)
        duration = max(info.duration, 1.0)
        command = [
            self.ffmpeg_path,
            "-y",
            "-i",
            request.input_path,
            "-vf",
            f"scale={request.target_width}:{request.target_height}:flags=lanczos",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-c:a",
            "copy",
            "-progress",
            "pipe:1",
            "-nostats",
            request.output_path,
        ]
        log(f"输入：{info.width}x{info.height}，{info.fps:.2f} fps，{info.duration:.1f} 秒")
        log("当前为 FFmpeg 测试缩放，不是 AI 超分。")
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        assert process.stdout is not None
        last_progress = 0.0
        for line in process.stdout:
            if cancel.is_set():
                process.terminate()
                process.wait(timeout=5)
                raise InterruptedError("任务已停止")
            if line.startswith("out_time_ms="):
                try:
                    seconds = int(line.split("=", 1)[1]) / 1_000_000
                    last_progress = min(seconds / duration, 0.99)
                    progress(last_progress, f"编码中 {last_progress * 100:.1f}%")
                except ValueError:
                    pass
            elif line.strip() and not line.startswith(("frame=", "fps=", "stream_")):
                log(line.strip())
        return_code = process.wait()
        if cancel.is_set():
            raise InterruptedError("任务已停止")
        if return_code != 0:
            raise RuntimeError(f"FFmpeg 退出码：{return_code}")
        progress(1.0, "处理完成")


class RealEsrganBackend(UpscalerBackend):
    name = "realesrgan"

    def __init__(self, ffmpeg_path: str, ffprobe_path: str, realesrgan_path: str) -> None:
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path
        self.realesrgan_path = realesrgan_path

    def run(
        self,
        request: UpscaleRequest,
        progress: ProgressCallback,
        log: LogCallback,
        cancel: Event,
    ) -> None:
        if not self.realesrgan_path or not shutil.which(self.realesrgan_path):
            raise RuntimeError("未找到 realesrgan-ncnn-vulkan，请先在设置中填写可执行文件路径")

        info = probe_video(self.ffprobe_path, request.input_path)
        fps = info.fps or 30.0
        with tempfile.TemporaryDirectory(prefix="video-upscaler-") as temp_dir:
            root = Path(temp_dir)
            source_frames = root / "source"
            result_frames = root / "result"
            source_frames.mkdir()
            result_frames.mkdir()
            extract_command = [
                self.ffmpeg_path,
                "-y",
                "-i",
                request.input_path,
                "-vsync",
                "0",
                str(source_frames / "%08d.png"),
            ]
            log("第一阶段：提取视频帧")
            _run_process(extract_command, cancel, log)
            progress(0.10, "视频帧提取完成")

            upscale_command = [
                self.realesrgan_path,
                "-i",
                str(source_frames),
                "-o",
                str(result_frames),
                "-n",
                request.model,
                "-s",
                "4",
                "-t",
                str(request.tile_size),
                "-f",
                "png",
            ]
            log("第二阶段：Real-ESRGAN AI 超分")
            process = subprocess.Popen(
                upscale_command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            assert process.stdout is not None
            while process.poll() is None:
                if cancel.is_set():
                    process.terminate()
                    process.wait(timeout=5)
                    raise InterruptedError("任务已停止")
                completed = len(list(result_frames.glob("*.png")))
                source_count = max(len(list(source_frames.glob("*.png"))), 1)
                ratio = min(completed / source_count, 1.0)
                progress(0.10 + ratio * 0.75, f"AI 超分中 {ratio * 100:.1f}%")
                line = process.stdout.readline()
                if line.strip():
                    log(line.strip())
                time.sleep(0.2)
            for line in process.stdout:
                if line.strip():
                    log(line.strip())
            if process.returncode != 0:
                raise RuntimeError(f"Real-ESRGAN 退出码：{process.returncode}")
            progress(0.85, "AI 超分完成，正在封装视频")

            assemble_command = [
                self.ffmpeg_path,
                "-y",
                "-framerate",
                f"{fps:.6f}",
                "-i",
                str(result_frames / "%08d.png"),
                "-i",
                request.input_path,
                "-map",
                "0:v:0",
                "-map",
                "1:a?",
                "-vf",
                f"scale={request.target_width}:{request.target_height}:flags=lanczos",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-c:a",
                "copy",
                "-shortest",
                request.output_path,
            ]
            _run_process(assemble_command, cancel, log)
            progress(1.0, "处理完成")

