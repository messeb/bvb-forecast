"""Input ports: raw source adapters with an on-disk cache."""

from __future__ import annotations

import logging
import time
from pathlib import Path

import requests

from ..config import HTTP_TIMEOUT, USER_AGENT

log = logging.getLogger(__name__)


def fetch_cached(url: str, path: Path, refresh: bool, retries: int = 3) -> Path:
    """Download ``url`` to ``path`` unless a cached copy exists and refresh is False."""
    if path.exists() and not refresh:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            resp = requests.get(url, timeout=HTTP_TIMEOUT, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_bytes(resp.content)
            tmp.replace(path)
            log.info("fetched %s (%d bytes)", url, len(resp.content))
            return path
        except requests.RequestException as err:  # pragma: no cover - network
            last_err = err
            time.sleep(2**attempt)
    if path.exists():
        log.warning("refresh of %s failed (%s); using cached copy", url, last_err)
        return path
    raise RuntimeError(f"could not fetch {url}: {last_err}")
