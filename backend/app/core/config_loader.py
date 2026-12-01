from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List


EXPECTED_CONFIG_FILES: List[str] = [
    "spam_rules.json",
    "spam_signatures.json",
    "quality_rules.json",
    "quality_weights.json",
    "crawler_rules.json",
    "ai_rubric.json",
    "recovery_rules.json",
    "decision_rules.json",
]


@dataclass(frozen=True)
class LoadedConfig:
    """Represents a single declarative JSON config file and its integrity hash."""

    name: str
    version: str
    production_enabled: bool
    sha256: str
    payload: Dict[str, Any]


def load_all_configs(config_dir: Path) -> Dict[str, LoadedConfig]:
    """Load and validate all declarative rule/configuration files without enabling draft logic."""
    if not config_dir.exists() or not config_dir.is_dir():
        raise FileNotFoundError(f"Config directory not found: {config_dir}")

    loaded: Dict[str, LoadedConfig] = {}
    for filename in EXPECTED_CONFIG_FILES:
        file_path = config_dir / filename
        if not file_path.exists():
            raise FileNotFoundError(f"Required config file missing: {file_path}")

        raw_bytes = file_path.read_bytes()
        sha256 = hashlib.sha256(raw_bytes).hexdigest()
        payload = json.loads(raw_bytes.decode("utf-8"))

        version = str(payload.get("version", "unknown"))
        # Draft configs without explicit production_enabled=true remain disabled.
        production_enabled = bool(payload.get("production_enabled", False))

        loaded[filename] = LoadedConfig(
            name=filename,
            version=version,
            production_enabled=production_enabled,
            sha256=sha256,
            payload=payload,
        )

    return loaded
