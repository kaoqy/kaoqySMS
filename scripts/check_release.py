"""Verify that a stable release tag agrees with all shipped version declarations."""
from __future__ import annotations

import ast
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION_PATTERN = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"


def main(version: str) -> None:
    if not re.fullmatch(VERSION_PATTERN, version):
        raise SystemExit(f"Expected stable MAJOR.MINOR.PATCH, got {version!r}")

    backend = ast.parse((ROOT / "backend/app/__init__.py").read_text(encoding="utf-8"))
    package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "frontend/package-lock.json").read_text(encoding="utf-8"))
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    match = re.search(r"^\s*image:\s*ghcr\.io/kaoqy/kaoqysms:([\w.]+)\s*$", compose, re.M)
    declared = {
        "backend/app/__init__.py": next((
            ast.literal_eval(node.value)
            for node in backend.body
            if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "__version__"
                for target in node.targets
            )
        ), None),
        "pyproject.toml": tomllib.loads(
            (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        )["project"]["version"],
        "frontend/package.json": package["version"],
        "frontend/package-lock.json": lock["version"],
        "frontend/package-lock.json root package": lock["packages"][""]["version"],
        "docker-compose.yml": match.group(1) if match else None,
    }
    errors = [f"{name}={value!r}" for name, value in declared.items() if value != version]
    if errors:
        raise SystemExit(f"v{version} does not match:\n" + "\n".join(errors))
    print(f"v{version} matches all {len(declared)} version declarations")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python scripts/check_release.py MAJOR.MINOR.PATCH")
    main(sys.argv[1])
