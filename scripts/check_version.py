#!/usr/bin/env python3
"""Guard the single source of truth for the release version.

`extra.version` in mkdocs.yml is the only place the release number may be
written. Theme templates read it as `config.extra.version`, so they are checked
for hard-coded copies. Markdown cannot read `extra` without the macros plugin
(which would break the handlebars samples in model-view-controller.md), so the
few requirement lines that must name a version are compared against it here.

Run locally with `python3 scripts/check_version.py`; CI runs it before building.
"""

from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SEMVER = r"\d+\.\d+\.\d+"


def load_config() -> dict:
    import yaml

    class Loader(yaml.SafeLoader):
        pass

    # mkdocs.yml uses !!python/name: tags for markdown extensions
    Loader.add_multi_constructor("!", lambda loader, suffix, node: None)
    Loader.add_multi_constructor(
        "tag:yaml.org,2002:python/name:", lambda loader, suffix, node: None
    )
    return yaml.load((ROOT / "mkdocs.yml").read_text(encoding="utf-8"), Loader=Loader)


def main() -> int:
    config = load_config()
    version = str(config["extra"]["version"])
    problems: list[str] = []
    checked = 0

    # 1. exactly one literal occurrence in mkdocs.yml, and it is extra.version
    raw_config = (ROOT / "mkdocs.yml").read_text(encoding="utf-8")
    occurrences = len(re.findall(rf"(?<![\d.]){re.escape(version)}(?![\d.])", raw_config))
    checked += 1
    if occurrences != 1:
        problems.append(
            f"mkdocs.yml: version {version} appears {occurrences} times, expected exactly 1 "
            "(inside extra.version); use {{ config.extra.version }} in templates instead"
        )

    # 2. no theme file may hard-code it
    for path in sorted((ROOT / "theme").rglob("*")):
        if path.suffix not in {".html", ".js", ".css"}:
            continue
        text = path.read_text(encoding="utf-8")
        checked += 1
        if re.search(rf"(?<![\d.])v?{re.escape(version)}(?![\d.])", text):
            problems.append(
                f"{path.relative_to(ROOT)}: hard-codes {version}; "
                "use {{ config.extra.version }}"
            )

    # 3. requirement lines in docs must match the release, for any typeix
    #    package — a new addon's requirement line is covered automatically
    requirement = re.compile(r"`@typeix/[a-z0-9-]+`\s*`\^(" + SEMVER + r")`")
    reported: set[tuple[pathlib.Path, str]] = set()
    for path in sorted((ROOT / "docs").rglob("*.md")):
        rel = path.relative_to(ROOT)
        for match in requirement.finditer(path.read_text(encoding="utf-8")):
            checked += 1
            if match.group(1) != version:
                reported.add((rel, match.group(1)))
                problems.append(
                    f"{rel}: requires a @typeix package at "
                    f"^{match.group(1)}, release is {version}"
                )

    # 4. a backticked caret pin of the release's own major must be the release.
    #    This catches drift in prose, which check 3 misses because it only looks
    #    for the requirement-line format. docs/benchmarks.md is exempt: its
    #    version column records what was measured, not the current release, and
    #    rewriting it would claim a benchmark that never ran.
    exempt = {pathlib.Path("docs/benchmarks.md")}
    release_major = version.split(".")[0]
    prose_pin = re.compile(r"`\^(" + SEMVER + r")`")
    for path in sorted((ROOT / "docs").rglob("*.md")):
        rel = path.relative_to(ROOT)
        if rel in exempt:
            continue
        for match in prose_pin.finditer(path.read_text(encoding="utf-8")):
            if match.group(1).split(".")[0] != release_major:
                continue  # a different major is another library, e.g. graphql ^16
            checked += 1
            if match.group(1) != version and (rel, match.group(1)) not in reported:
                reported.add((rel, match.group(1)))
                problems.append(
                    f"{rel}: pins ^{match.group(1)}, release is {version} "
                    "(state no version in prose, or the current one)"
                )

    # 5. the roadmap heading must not embed a patch-level version
    roadmap = (ROOT / "docs/roadmap.md").read_text(encoding="utf-8")
    checked += 1
    if re.search(r"^##\s+Current\s*\(\d", roadmap, re.M):
        problems.append(
            "docs/roadmap.md: heading embeds a version; use '## Current release'"
        )

    if problems:
        print(f"version check failed (release {version}):", file=sys.stderr)
        for item in problems:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(f"version {version}: {checked} checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
