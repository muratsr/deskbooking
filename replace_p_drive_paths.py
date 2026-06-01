#!/usr/bin/env python3
"""Replace Windows P: drive paths with a Linux mount path.

Examples:
    python3 replace_p_drive_paths.py /path/to/project --linux-root /mnt/pdrive
    python3 replace_p_drive_paths.py /path/to/project --linux-root /mnt/pdrive --write
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

DEFAULT_EXCLUDES = {
    ".git",
    ".hg",
    ".svn",
    ".idea",
    ".vscode",
    "__pycache__",
    "node_modules",
    "vendor",
    "dist",
    "build",
    "target",
    ".venv",
    "venv",
}

TEXT_EXTENSIONS = {
    ".bat",
    ".cfg",
    ".conf",
    ".config",
    ".cs",
    ".css",
    ".env",
    ".go",
    ".h",
    ".hpp",
    ".html",
    ".ini",
    ".java",
    ".js",
    ".json",
    ".jsx",
    ".md",
    ".php",
    ".ps1",
    ".py",
    ".rb",
    ".rs",
    ".sh",
    ".sql",
    ".toml",
    ".ts",
    ".tsx",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}

P_DRIVE_PATTERN = re.compile(r"(?i)P:(?P<path>(?:\\{1,2}|/)[^\"'\s<>|]*)")


def normalize_linux_root(linux_root: str) -> str:
    """Return a Linux mount root without a trailing slash, except for /."""
    normalized = linux_root.replace("\\", "/").rstrip("/")
    return normalized or "/"


def replace_p_drive_references(text: str, linux_root: str) -> tuple[str, int]:
    """Replace P: drive references in text and return changed text plus count."""
    root = normalize_linux_root(linux_root)

    def replacement(match: re.Match[str]) -> str:
        raw_path = match.group("path") or ""
        cleaned_path = raw_path.replace("\\", "/").lstrip("/")
        if not cleaned_path:
            return root
        if root == "/":
            return f"/{cleaned_path}"
        return f"{root}/{cleaned_path}"

    return P_DRIVE_PATTERN.subn(replacement, text)


def is_probably_binary(path: Path) -> bool:
    """Detect binary files by scanning for NUL bytes in the first chunk."""
    try:
        with path.open("rb") as handle:
            return b"\0" in handle.read(4096)
    except OSError:
        return True


def should_consider_file(path: Path, include_all_text: bool) -> bool:
    """Return True when a file should be scanned."""
    if include_all_text:
        return not is_probably_binary(path)
    return path.suffix.lower() in TEXT_EXTENSIONS and not is_probably_binary(path)


def iter_candidate_files(root: Path, include_all_text: bool) -> list[Path]:
    """Return files under root while skipping excluded directories."""
    candidates: list[Path] = []
    for path in root.rglob("*"):
        if any(part in DEFAULT_EXCLUDES for part in path.parts):
            continue
        if path.is_file() and should_consider_file(path, include_all_text):
            candidates.append(path)
    return candidates


def process_file(path: Path, linux_root: str, write: bool) -> int:
    """Process a single file and return the number of replacements."""
    try:
        original = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        original = path.read_text(encoding="latin-1")

    updated, count = replace_p_drive_references(original, linux_root)
    if count and write:
        path.write_text(updated, encoding="utf-8")
    return count


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Replace Windows P: drive references with a Linux mount path."
    )
    parser.add_argument("root", type=Path, help="Directory tree to scan.")
    parser.add_argument(
        "--linux-root",
        default="/mnt/pdrive",
        help="Linux mount path replacing P: (default: /mnt/pdrive).",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write replacements. Without this flag, only reports what would change.",
    )
    parser.add_argument(
        "--include-all-text",
        action="store_true",
        help="Scan all non-binary files instead of only known text/code extensions.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    root = args.root.resolve()
    if not root.exists():
        print(f"ERROR: root path does not exist: {root}")
        return 2
    if not root.is_dir():
        print(f"ERROR: root path must be a directory: {root}")
        return 2

    total_replacements = 0
    changed_files = 0
    mode = "WRITE" if args.write else "DRY RUN"
    print(f"Mode: {mode}")
    print(f"Scanning: {root}")
    print(f"Linux root: {normalize_linux_root(args.linux_root)}")

    for path in iter_candidate_files(root, args.include_all_text):
        count = process_file(path, args.linux_root, args.write)
        if count:
            changed_files += 1
            total_replacements += count
            print(f"{path}: {count} replacement(s)")

    print(f"Changed files: {changed_files}")
    print(f"Total replacements: {total_replacements}")
    if not args.write and total_replacements:
        print("Dry run only. Re-run with --write to modify files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
