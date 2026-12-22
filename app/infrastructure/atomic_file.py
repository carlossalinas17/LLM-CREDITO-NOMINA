"""Write a file in one step, so an interrupted write leaves the earlier content."""

from pathlib import Path


def replace_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".tmp")
    partial.write_text(text, encoding="utf-8", newline="\n")
    partial.replace(path)
