"""Run all reliability proof tests (Rules 1-7 + single-shot redo) and save report."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def main() -> None:
    out_dir = BASE_DIR / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "pytest", "-v", "--tb=short"]
    res = subprocess.run(cmd, cwd=str(BASE_DIR), capture_output=True, text=True)
    report = f"$ {' '.join(cmd)}\n\n{res.stdout}\n{res.stderr}\nExit code: {res.returncode}\n"
    report_path = out_dir / "test_proofs_report.txt"
    report_path.write_text(report, encoding="utf-8")
    print(report)
    sys.exit(res.returncode)


if __name__ == "__main__":
    main()
