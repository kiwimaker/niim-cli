"""Template loading from bundled local presets with optional remote HTTP backend."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from importlib import resources
from typing import Any

ENV_API_URL = "NIIM_API_URL"


def get_configured_api_url(url: str | None = None) -> str | None:
    """Resolve an optional remote backend URL from `--url` or `NIIM_API_URL`."""
    candidate = url if url is not None else os.environ.get(ENV_API_URL)
    if not candidate:
        return None
    cleaned = candidate.strip()
    return cleaned or None


def normalize_api_url(url: str | None = None) -> str | None:
    """Normalize a base URL or full endpoint into `.../api/templates`, or return None."""
    base = get_configured_api_url(url)
    if not base:
        return None
    base = base.rstrip("/")
    if base.endswith("/app"):
        base = base[: -len("/app")]
    if base.endswith("/api/templates"):
        return base
    return f"{base}/api/templates"


def load_local_presets() -> list[dict[str, Any]]:
    """Load the bundled `presets.json` shipped inside the `niim_cli` package."""
    preset_file = resources.files("niim_cli").joinpath("assets", "presets.json")
    if not preset_file.is_file():
        return []
    data = json.loads(preset_file.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        return []
    out: list[dict[str, Any]] = []
    for item in data:
        if isinstance(item, dict):
            copied = dict(item)
            copied.setdefault("source", "local_preset")
            out.append(copied)
    return out


def fetch_remote_templates(url: str | None = None, *, timeout: float = 5.0) -> list[dict[str, Any]]:
    """Fetch templates from a configured remote backend URL."""
    endpoint = normalize_api_url(url)
    if not endpoint:
        raise ValueError(f"No remote API URL configured (pass --url or set {ENV_API_URL}).")
    req = urllib.request.Request(
        endpoint,
        headers={"Accept": "application/json", "User-Agent": "niim-cli/0.1"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError(f"Unexpected response from {endpoint}: expected a JSON array.")
    out: list[dict[str, Any]] = []
    for item in data:
        if isinstance(item, dict):
            copied = dict(item)
            copied.setdefault("source", "remote")
            out.append(copied)
    return out


def list_templates(
    *,
    url: str | None = None,
    timeout: float = 5.0,
    include_presets: bool = True,
) -> dict[str, Any]:
    """List bundled local presets, optionally merged with a remote template backend."""
    endpoint = normalize_api_url(url)
    remote: list[dict[str, Any]] = []
    remote_ok = False
    remote_error: str | None = None

    if endpoint is not None:
        try:
            remote = fetch_remote_templates(endpoint, timeout=timeout)
            remote_ok = True
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as err:
            remote_error = str(err)

    presets = load_local_presets() if (include_presets or not remote_ok) else []
    combined: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for item in remote:
        tid = str(item.get("id", ""))
        if tid:
            seen_ids.add(tid)
        combined.append(item)
    for preset in presets:
        tid = str(preset.get("id", ""))
        if tid and tid in seen_ids:
            continue
        combined.append(preset)

    return {
        "endpoint": endpoint,
        "remote_ok": remote_ok,
        "remote_error": remote_error,
        "remote_count": len(remote),
        "preset_count": len(presets),
        "fallback_used": endpoint is not None and not remote_ok,
        "templates": combined,
    }


def resolve_template(
    template_id: str,
    *,
    url: str | None = None,
    timeout: float = 4.0,
) -> dict[str, Any] | None:
    """Resolve a template by ID (or case-insensitive name) from local presets and optional remote backend."""
    needle = template_id.strip()
    if not needle:
        return None
    # Check bundled local presets first by exact ID (instant, offline)
    local = load_local_presets()
    for item in local:
        if item.get("id") == needle:
            return item
    # Query remote backend only when explicitly configured via --url or NIIM_API_URL
    if normalize_api_url(url) is not None:
        try:
            remote = fetch_remote_templates(url, timeout=timeout)
            for item in remote:
                if item.get("id") == needle or str(item.get("name", "")).strip().lower() == needle.lower():
                    return item
        except Exception:
            pass
    # Match by name in bundled local presets
    for item in local:
        if str(item.get("name", "")).strip().lower() == needle.lower():
            return item
    return None
