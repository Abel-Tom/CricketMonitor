from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


class JsonStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.latest_dir = self.root / "latest"
        self.history_dir = self.root / "history"
        self.latest_dir.mkdir(parents=True, exist_ok=True)
        self.history_dir.mkdir(parents=True, exist_ok=True)

    def save_snapshot(self, category: str, key: str, data: Any, scraped_at: datetime) -> tuple[bool, Path]:
        payload = to_jsonable(data)
        latest_path = self.latest_dir / category / f"{safe_name(key)}.json"
        history_path = self.history_dir / category / safe_name(key) / f"{scraped_at:%Y%m%dT%H%M%S%z}.json"
        latest_path.parent.mkdir(parents=True, exist_ok=True)
        history_path.parent.mkdir(parents=True, exist_ok=True)

        encoded = stable_json(payload)
        previous = latest_path.read_text(encoding="utf-8") if latest_path.exists() else None
        changed = previous != encoded
        if changed:
            atomic_write(latest_path, encoded)
            atomic_write(history_path, encoded)
        return changed, latest_path

    def load_latest(self, category: str, key: str) -> dict[str, Any] | None:
        path = self.latest_dir / category / f"{safe_name(key)}.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))


def to_jsonable(value: Any) -> Any:
    if is_dataclass(value):
        if hasattr(value, "to_dict"):
            return value.to_dict()
        return to_jsonable(asdict(value))
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): to_jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(item) for item in value]
    return value


def stable_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def atomic_write(path: Path, content: str) -> None:
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def safe_name(value: str) -> str:
    digest = hashlib.sha1(value.encode("utf-8")).hexdigest()[:8]
    cleaned = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in value).strip("-")
    return f"{cleaned[:80]}-{digest}" if cleaned else digest
