from __future__ import annotations

from pathlib import Path

from app.providers.music import generate_music_bed
from app.video.ffmpeg_util import probe_duration, run_ffmpeg


def _esc_filter_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def assemble_reel(
    *,
    shot_clip_paths: list[str],
    voiceover_path: str,
    captions_ass_path: str,
    output_mp4: Path,
    music_seed: int = 7,
) -> tuple[str, float]:
    """Concatenate 3 shots, mix voice-over + ducked music bed, and burn word-timed ASS captions."""
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    work_dir = output_mp4.parent
    concat_list = work_dir / "concat.txt"
    lines = []
    for p in shot_clip_paths:
        safe = str(Path(p).resolve()).replace("'", "'\\''")
        lines.append(f"file '{safe}'\n")
    concat_list.write_text("".join(lines), encoding="utf-8")

    stitched_silent = work_dir / "stitched_silent.mp4"
    run_ffmpeg(
        [
            "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-pix_fmt", "yuv420p", "-r", "30",
            str(stitched_silent),
        ]
    )

    total_dur = max(10.0, probe_duration(stitched_silent) or 11.5)
    music_wav = work_dir / "music_bed.wav"
    generate_music_bed(music_wav, duration_sec=total_dur + 1.0, seed=music_seed)

    # Mix voiceover (foreground) + music bed (ducked cleanly to 0.16 volume)
    ass_escaped = _esc_filter_path(Path(captions_ass_path))
    has_vo = bool(voiceover_path and Path(voiceover_path).exists())
    has_ass = bool(captions_ass_path and Path(captions_ass_path).exists())

    vf_arg = f"ass='{ass_escaped}'" if has_ass else "null"

    if has_vo:
        filter_complex = (
            f"[0:v]{vf_arg}[vout];"
            f"[1:a]volume=1.15,apad=whole_dur={total_dur:.2f}[vo];"
            f"[2:a]volume=0.16,afade=t=in:st=0:d=0.4,afade=t=out:st={max(0.5, total_dur - 1.2):.2f}:d=1.2[bg];"
            f"[vo][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        )
        run_ffmpeg(
            [
                "-i", str(stitched_silent),
                "-i", str(voiceover_path),
                "-i", str(music_wav),
                "-filter_complex", filter_complex,
                "-map", "[vout]", "-map", "[aout]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                "-t", f"{total_dur:.2f}",
                "-movflags", "+faststart",
                str(output_mp4),
            ]
        )
    else:
        run_ffmpeg(
            [
                "-i", str(stitched_silent),
                "-i", str(music_wav),
                "-vf", vf_arg,
                "-map", "0:v", "-map", "1:a",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                "-t", f"{total_dur:.2f}",
                "-movflags", "+faststart",
                str(output_mp4),
            ]
        )

    final_dur = probe_duration(output_mp4) or total_dur
    return str(output_mp4), round(final_dur, 2)
