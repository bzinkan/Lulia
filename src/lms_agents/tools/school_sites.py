"""Shared offline site denials for browser sources, observations and receipts."""
import json
from pathlib import Path

_policy = json.loads((Path(__file__).resolve().parents[1] / "config" / "school_blocked_hosts.json").read_text())
_hosts = frozenset(_policy["hosts"])
_suffixes = frozenset(_policy["suffixes"])


def blocked_host(host: str) -> bool:
    parts = host.lower().rstrip(".").split(".")
    return parts[-1] in _suffixes or any(".".join(parts[i:]) in _hosts for i in range(len(parts)))
