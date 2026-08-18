"""
Turns sample_resume.txt into sample_resume.pdf.

Run from the repository root:

    python sample_data/generate_sample_pdf.py

The PDF is committed to the repo so you can upload it straight away, but this
script means you can regenerate it after editing the text file.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend" / "tests"))

from pdf_builder import build_pdf_from_text  # noqa: E402


def main() -> None:
    source = ROOT / "sample_data" / "sample_resume.txt"
    target = ROOT / "sample_data" / "sample_resume.pdf"

    target.write_bytes(build_pdf_from_text(source.read_text()))
    print(f"Wrote {target.relative_to(ROOT)} ({target.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
