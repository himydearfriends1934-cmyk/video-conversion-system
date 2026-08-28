from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path


def _config_path() -> Path:
    root = Path(os.environ.get("APPDATA", Path.home())) / ".video-upscaler"
    return root / "config.json"


@dataclass
class AppConfig:
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    realesrgan_path: str = ""
    output_dir: str = ""
    tile_size: int = 128

    @classmethod
    def load(cls) -> "AppConfig":
        path = _config_path()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return cls()
        values = {key: data[key] for key in asdict(cls()) if key in data}
        return cls(**values)

    def save(self) -> None:
        path = _config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

