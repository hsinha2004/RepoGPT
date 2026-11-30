# -*- coding: utf-8 -*-
"""Main build script to assemble the complete LaTeX Major Project Report and SRS."""

import os
import sys

# Ensure current directory is in path
sys.path.insert(0, os.path.dirname(__file__))

from preamble import get_preamble
from front_matter import get_front_matter
from part1_chapters import get_part1
from part2_srs import get_part2
from appendices import get_appendices

def assemble_latex():
    parts = [
        get_preamble(),
        get_front_matter(),
        get_part1(),
        get_part2(),
        get_appendices()
    ]
    return "\n".join(parts)

def main():
    root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    docs_report_dir = os.path.join(root_dir, "docs", "report")
    os.makedirs(docs_report_dir, exist_ok=True)

    content = assemble_latex()

    # Target 1: docs/report/report.tex
    target1 = os.path.join(docs_report_dir, "report.tex")
    with open(target1, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Generated: {target1} ({len(content)} characters, {len(content.splitlines())} lines)")

    # Target 2: Root report.tex
    target2 = os.path.join(root_dir, "report.tex")
    with open(target2, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Generated: {target2} ({len(content)} characters, {len(content.splitlines())} lines)")

if __name__ == "__main__":
    main()
