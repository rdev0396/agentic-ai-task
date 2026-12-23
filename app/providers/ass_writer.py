from __future__ import annotations

from pathlib import Path

from app.core.models import WordTiming


class AssCaptionWriter:
    """Builds TikTok/Reels-style ASS subtitles with active-word highlighting."""

    def __init__(self, width: int = 720, height: int = 1280, chunk_size: int = 4) -> None:
        self.width = width
        self.height = height
        self.chunk_size = chunk_size

    @staticmethod
    def _fmt_time(sec: float) -> str:
        sec = max(0.0, sec)
        cs = min(99, int(round((sec - int(sec)) * 100)))
        return f"{int(sec // 3600)}:{int((sec % 3600) // 60):02d}:{int(sec % 60):02d}.{cs:02d}"

    @staticmethod
    def _escape(text: str) -> str:
        return text.replace("\\", "").replace("{", "(").replace("}", ")")

    @staticmethod
    def _highlight_color(accent_hex: str) -> str:
        hx = accent_hex.lstrip("#")
        if len(hx) != 6 or hx.lower() == "8b5cf6":
            return "&H0038E8FF"
        return f"&H00{hx[4:6].upper()}{hx[2:4].upper()}{hx[0:2].upper()}"

    def write(self, timings: list[WordTiming], output_path: Path, accent_hex: str = "#8b5cf6") -> str:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        hl = self._highlight_color(accent_hex)
        lines = [
            f"[Script Info]\nTitle: Reels Word Captions\nScriptType: v4.00+\n"
            f"PlayResX: {self.width}\nPlayResY: {self.height}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
            "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
            "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Reels,DejaVu Sans,44,&H00FFFFFF,&H00CCCCCC,&H00000000,&H99000000,1,0,0,0,100,100,0.5,0,1,4,2,2,54,54,230,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        ]
        for i in range(0, len(timings), self.chunk_size):
            group = timings[i : i + self.chunk_size]
            for idx, wt in enumerate(group):
                end = group[idx + 1].start if idx + 1 < len(group) else max(wt.end, wt.start + 0.25)
                end = max(end, wt.start + 0.12)
                words = [
                    f"{{\\c{hl}\\fscx110\\fscy110}}{self._escape(it.word.upper())}{{\\c&H00FFFFFF\\fscx100\\fscy100}}"
                    if j == idx else self._escape(it.word.upper())
                    for j, it in enumerate(group)
                ]
                lines.append(f"Dialogue: 0,{self._fmt_time(wt.start)},{self._fmt_time(end)},Reels,,0,0,0,,{' '.join(words)}\n")
        output_path.write_text("".join(lines), encoding="utf-8")
        return str(output_path)
