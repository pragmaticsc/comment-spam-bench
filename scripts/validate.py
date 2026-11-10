#!/usr/bin/env python3
"""Validate one or more dataset JSONL files. Exit 1 on any error."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from csb.schema import validate_file  # noqa: E402

DEFAULT = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "v0", "seed.jsonl")]


def main(paths):
    bad = False
    for path in paths or DEFAULT:
        rep = validate_file(path)
        for w in rep.warnings:
            print(f"WARN {path}: {w}")
        for e in rep.errors:
            print(f"ERROR {path}: {e}")
        print(f"{path}: {rep.count} items, {len(rep.errors)} errors, {len(rep.warnings)} warnings")
        bad |= not rep.ok
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
