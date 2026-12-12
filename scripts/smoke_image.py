"""Run inside the built container; only localhost is used, no upstream credentials."""
from __future__ import annotations

import json
import os
import re
import time
from urllib.error import URLError
from urllib.request import urlopen

BASE = "http://127.0.0.1:8000"


def get(path: str) -> bytes:
    with urlopen(BASE + path, timeout=3) as response:
        return response.read()


def get_data(path: str) -> dict:
    payload = json.loads(get(path))
    if not payload.get("ok"):
        raise RuntimeError(f"Request did not succeed: {path}")
    return payload["data"]


def main() -> None:
    for attempt in range(30):
        try:
            if get_data("/api/public/health")["status"] == "up":
                break
        except (OSError, URLError):
            if attempt == 29:
                raise
        time.sleep(2)
    else:
        raise RuntimeError("Container did not become healthy")

    info = get_data("/api/public/setup-status")
    if info["version"] != os.environ["RELEASE_VERSION"] or info["needs_setup"] is not True:
        raise RuntimeError(f"Unexpected setup metadata: {info!r}")
    html = get("/").decode("utf-8")
    script = re.search(r'src="(/assets/[^"<>]+\.js)"', html)
    if not script or not get(script.group(1)):
        raise RuntimeError("The compiled frontend was not served")
    if b'id="app"' not in get("/admin/login"):
        raise RuntimeError("SPA history route does not serve the frontend")
    print(f"Healthy kaoqySMS v{info['version']}; setup and built frontend are available.")


if __name__ == "__main__":
    main()
