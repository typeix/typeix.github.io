"""Cache busting for static assets (CSS and JS).

GitHub Pages serves assets with `cache-control: max-age=600` and our asset names
carry no content hash, so after a deploy a browser can keep an old stylesheet or
script while loading new HTML — the mismatch looks like a broken build.

This hook hashes the bytes of every static asset we ship (stylesheets and
scripts, from both the theme override directory and docs) once per build and
exposes the result as `config.extra.asset_hashes`, keyed by the path the file is
published under. Templates append it as `?v=<hash>`, so the URL changes exactly
when the content does: no needless re-downloads on an unchanged build, and no
stale asset on a changed one.
"""

from __future__ import annotations

import hashlib
import pathlib
from typing import Any

# File types worth cache busting. Images are not included: they are far larger,
# rarely change without a new filename, and re-downloading them is expensive.
SUFFIXES = (".css", ".js")


def _theme_root(config: Any) -> pathlib.Path | None:
    """Directory whose contents are copied verbatim into the site root."""
    custom_dir = getattr(config["theme"], "custom_dir", None)
    if not custom_dir:
        return None
    path = pathlib.Path(custom_dir)
    if not path.is_absolute():
        path = pathlib.Path(config["config_file_path"]).parent / path
    return path.resolve()


def _digest(path: pathlib.Path) -> str:
    # 10 hex chars is ample for cache busting and keeps URLs short.
    return hashlib.sha256(path.read_bytes()).hexdigest()[:10]


def _collect(root: pathlib.Path, hashes: dict[str, str], first_wins: bool) -> None:
    if not root.is_dir():
        return
    for asset in sorted(root.rglob("*")):
        if not asset.is_file() or asset.suffix not in SUFFIXES:
            continue
        key = asset.relative_to(root).as_posix()
        if first_wins:
            hashes.setdefault(key, _digest(asset))
        else:
            hashes[key] = _digest(asset)


def on_config(config: Any) -> Any:
    hashes: dict[str, str] = {}

    # Theme overrides are copied to the site root, so they take precedence.
    _collect(_theme_root(config), hashes, first_wins=False)
    # Anything served from docs keeps the theme value on a name collision.
    _collect(pathlib.Path(config["docs_dir"]), hashes, first_wins=True)

    if config.get("extra") is None:
        config["extra"] = {}
    config["extra"]["asset_hashes"] = hashes
    return config
