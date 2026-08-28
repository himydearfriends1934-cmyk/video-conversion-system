from __future__ import annotations

import queue
import threading
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable

from .backends import (
    FfmpegScaleBackend,
    RealEsrganBackend,
    UpscaleRequest,
)
from .config import AppConfig


class JobState(str, Enum):
    QUEUED = "排队中"
    RUNNING = "处理中"
    DONE = "已完成"
    FAILED = "失败"
    CANCELLED = "已停止"


@dataclass
class VideoJob:
    input_path: str
    output_path: str
    target_width: int
    target_height: int
    engine: str
    model: str
    tile_size: int
    state: JobState = JobState.QUEUED
    progress: float = 0.0
    message: str = ""
    error: str = ""
    id: int = field(default=0)


JobUpdate = Callable[[VideoJob], None]
LogUpdate = Callable[[VideoJob, str], None]


class JobManager:
    def __init__(self, config: AppConfig, on_update: JobUpdate, on_log: LogUpdate) -> None:
        self.config = config
        self.on_update = on_update
        self.on_log = on_log
        self.jobs: list[VideoJob] = []
        self._queue: queue.Queue[VideoJob | None] = queue.Queue()
        self._cancel = threading.Event()
        self._worker: threading.Thread | None = None
        self._next_id = 1

    def add(self, job: VideoJob) -> None:
        job.id = self._next_id
        self._next_id += 1
        self.jobs.append(job)
        self.on_update(job)

    def start(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        self._cancel.clear()
        pending = [job for job in self.jobs if job.state == JobState.QUEUED]
        for job in pending:
            self._queue.put(job)
        self._worker = threading.Thread(target=self._run, daemon=True)
        self._worker.start()

    def stop(self) -> None:
        self._cancel.set()

    def _run(self) -> None:
        while not self._cancel.is_set():
            try:
                job = self._queue.get_nowait()
            except queue.Empty:
                return
            job.state = JobState.RUNNING
            job.message = "开始处理"
            self.on_update(job)
            request = UpscaleRequest(
                input_path=job.input_path,
                output_path=job.output_path,
                target_width=job.target_width,
                target_height=job.target_height,
                engine=job.engine,
                model=job.model,
                tile_size=job.tile_size,
            )
            backend = self._backend_for(job.engine)
            try:
                backend.run(
                    request,
                    lambda value, message: self._progress(job, value, message),
                    lambda message: self.on_log(job, message),
                    self._cancel,
                )
                job.state = JobState.DONE
                job.progress = 1.0
                job.message = "处理完成"
            except InterruptedError:
                job.state = JobState.CANCELLED
                job.message = "已停止"
            except Exception as exc:
                job.state = JobState.FAILED
                job.error = str(exc)
                job.message = str(exc)
                self.on_log(job, f"错误：{exc}")
            self.on_update(job)
            self._queue.task_done()

    def _progress(self, job: VideoJob, value: float, message: str) -> None:
        job.progress = value
        job.message = message
        self.on_update(job)

    def _backend_for(self, engine: str):
        if engine == "AI 超分 (Real-ESRGAN)":
            return RealEsrganBackend(
                self.config.ffmpeg_path,
                self.config.ffprobe_path,
                self.config.realesrgan_path,
            )
        return FfmpegScaleBackend(self.config.ffmpeg_path, self.config.ffprobe_path)


def default_output_path(input_path: str, output_dir: str, width: int, height: int) -> str:
    source = Path(input_path)
    target_dir = Path(output_dir) if output_dir else source.parent / "output"
    target_dir.mkdir(parents=True, exist_ok=True)
    return str(target_dir / f"{source.stem}_{width}x{height}.mp4")

