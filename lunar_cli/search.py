import os
from pathlib import Path

from .engine import read, target

IGNORED = {"node_modules", "__pycache__", "build", "dist", "vendor", "web"}


def search(root, query):
    if not query or not isinstance(query, str):
        raise ValueError("Supply nonempty search text.")
    results = []
    inspected = 0
    for parent, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED and not d.startswith(".")
                         and (Path(parent) / d).resolve() == Path(parent) / d)
        for name in sorted(files):
            inspected += 1
            if inspected > 3000:
                return "\n".join(results + ["File scan limit reached."])
            relative = (Path(parent) / name).relative_to(root)
            try:
                lines = read(target(root, relative)).splitlines()
            except (ValueError, OSError):
                continue
            for number, line in enumerate(lines, 1):
                if query.casefold() in line.casefold():
                    results.append(f"{relative}:{number}: {line[:300]}")
                    if len(results) >= 100:
                        return "\n".join(results)
    return "\n".join(results) or "No matches."
