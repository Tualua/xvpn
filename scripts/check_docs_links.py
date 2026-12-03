#!/usr/bin/env python3
"""DOC-01: every relative Markdown link in README.md and docs/**/*.md must point to an existing file."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r"(?<!\!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
SKIP = ("http://", "https://", "mailto:", "#")


def files():
    readme = ROOT / "README.md"
    if readme.is_file():
        yield readme
    yield from sorted((ROOT / "docs").rglob("*.md"))


def main():
    broken = []
    for md in files():
        in_fence = False
        for no, line in enumerate(md.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for target in LINK.findall(line):
                if target.startswith(SKIP):
                    continue
                path = target.split("#", 1)[0]
                if not path:
                    continue
                if not (md.parent / path).resolve().exists():
                    broken.append(f"{md.relative_to(ROOT)}:{no}: broken link {target}")
    if broken:
        print("\n".join(broken), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
