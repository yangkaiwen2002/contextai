"""Local catalog of source-linked guidance, simulated policies and sample files."""

import json
from pathlib import Path

_LIBRARY = Path(__file__).resolve().parents[1] / "knowledge"


def _read(filename: str) -> list[dict]:
    return json.loads((_LIBRARY / filename).read_text(encoding="utf-8"))


def references() -> list[dict]:
    """Return fresh copies so request-specific scores cannot leak into the corpus."""
    catalog = _read("references.json")
    if (_LIBRARY / "standards.json").exists():
        catalog.extend(_read("standards.json"))
    return catalog


def examples() -> list[dict]:
    """Fictional inputs, separate from the reference index."""
    return _read("general.json") + _read("examples.json")
