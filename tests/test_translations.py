"""The German and English translations must offer the same texts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

TRANSLATIONS = Path(__file__).parents[1] / "custom_components" / "minol" / "translations"


def _keys(node: Any, prefix: str = "") -> set[str]:
    if not isinstance(node, dict):
        return {prefix}
    return {key for name, child in node.items() for key in _keys(child, f"{prefix}/{name}")}


def _load(language: str) -> Any:
    return json.loads((TRANSLATIONS / f"{language}.json").read_text(encoding="utf-8"))


def test_german_and_english_have_the_same_keys() -> None:
    assert _keys(_load("de")) == _keys(_load("en"))
