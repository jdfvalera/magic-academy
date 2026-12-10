"""Generate the settings reference (Markdown) straight from config.py, so docs never drift."""

from __future__ import annotations

import re
from pathlib import Path

from .config import Config

_FIELD = re.compile(r"^    (\w+): [^=]+?=\s*(.*?)(?:\s+#\s*(.*))?$")
_SECTION = re.compile(r"^    # --- (.+?) ---")
_MORE = re.compile(r"^\s{20,}#\s*(.*)$")       # a comment continued on the next line


def _fmt(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        vals = list(value.values())
        common = max(set(vals), key=vals.count)
        special = [f"{k} {v:g}" for k, v in value.items() if v != common]
        return ", ".join(special) + (f"; others {common:g}" if special else f"all {common:g}")
    if isinstance(value, float):
        return f"{value:g}"
    if isinstance(value, str):
        return f'"{value}"'
    return str(value)


def settings_markdown() -> str:
    cfg = Config()
    src = (Path(__file__).parent / "config.py").read_text().splitlines()
    start = next(i for i, line in enumerate(src) if line.startswith("class Config"))
    sections: list[tuple[str, list[list[str]]]] = []
    last: list[str] | None = None
    for line in src[start + 1:]:
        if line.startswith("    def "):
            break
        if m := _SECTION.match(line):
            sections.append((m.group(1), []))
            last = None
            continue
        if (m := _FIELD.match(line)) and sections:
            name, _, note = m.groups()
            last = [name, _fmt(getattr(cfg, name)), (note or "").strip()]
            sections[-1][1].append(last)
            continue
        if (m := _MORE.match(line)) and last is not None:
            last[2] = (last[2] + " " + m.group(1).strip()).strip()
            continue
        if line.strip() and not line.strip().startswith("#") and not line.strip().startswith(")"):
            last = None

    out = []
    for title, rows in sections:
        if not rows:
            continue
        out += [f"**{title[0].upper() + title[1:]}**", "", "| Setting | Default | What it does |", "|---|---|---|"]
        for name, default, note in rows:
            out.append(f"| `{name}` | {default} | {note.replace('|', '/')} |")
        out.append("")
    return "\n".join(out)


def update_readme(readme: str | Path = "README.md") -> bool:
    """Replace the block between the settings markers in the README. Returns True if changed."""
    path = Path(readme)
    text = path.read_text()
    a, b = "<!-- settings:start -->", "<!-- settings:end -->"
    if a not in text or b not in text:
        raise SystemExit(f"{path} has no {a} … {b} block")
    new = text.split(a)[0] + a + "\n" + settings_markdown() + "\n" + b + text.split(b)[1]
    if new != text:
        path.write_text(new)
    return new != text
