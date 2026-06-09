import json
from pathlib import Path
from typing import Any


def load_problems(file_path: Path) -> list[dict[str, Any]]:
    """Load interview problems from a JSON file."""
    if not file_path.exists():
        return []

    with file_path.open("r", encoding="utf-8") as problems_file:
        return json.load(problems_file)


def get_topics(problems: list[dict[str, Any]]) -> list[str]:
    """Return a sorted list of unique problem topics."""
    topics = {problem["topic"] for problem in problems}
    return sorted(topics)
