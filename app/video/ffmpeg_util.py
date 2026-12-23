from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def get_ffmpeg_bin() -> str:
    sys_bin = shutil.which("ffmpeg")
    if sys_bin:
        return sys_bin
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def run_ffmpeg(args: list[str], timeout: int = 180) -> subprocess.CompletedProcess[str]:
    cmd = [get_ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", *args]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({res.returncode}): {res.stderr.strip()[-600:]}")
    return res


def probe_duration(media_path: str | Path) -> float:
    """Measure media duration using ffmpeg stderr (works even without ffprobe binary)."""
    cmd = [get_ffmpeg_bin(), "-i", str(media_path)]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    import re

    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", res.stderr)
    if not m:
        return 0.0
    h, mn, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return round(h * 3600 + mn * 60 + s, 3)
