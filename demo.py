"""Reproduce a stale browser record without opening or posting a real game."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

if __package__:
    from .check import inspect_zip
    from .decision import CHECKS, decide
else:
    from check import inspect_zip
    from decision import CHECKS, decide


def demo():
    # The same filename is used for both builds. The page remains identical.
    with TemporaryDirectory() as folder:
        path = Path(folder) / "game.zip"
        def build(color):
            with ZipFile(path, "w") as archive:
                archive.writestr(ZipInfo("index.html"), '<button onclick="this.remove()">Go</button><img src="moon.svg">')
                archive.writestr(ZipInfo("moon.svg"), (
                    '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64">'
                    f'<circle fill="{color}" cx="32" cy="32" r="31"/></svg>'
                ))
            return inspect_zip(path)
        first = build("gold")
        simulated = {"sha256": first["sha256"], "checks": dict.fromkeys(CHECKS, "pass")}
        current = build("ivory")
        return {
            "fixture": "Synthetic checks for build A. No browser was run.",
            "archive": path.name,
            "build_A": first,
            "build_B": current,
            "A_checks_on_A": decide(first, simulated),
            "A_checks_on_B": decide(current, simulated),
            "knolo_search": "stale smoke evidence",
        }


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
