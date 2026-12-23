"""Basic load test: a real local server, several users at once, a temporary copy of the demo database."""

import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import numpy as np

USER_COUNTS = (1, 10, 30)
SECONDS = 8  # per user count
WEEK = 13


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_until_ready(url: str, server: subprocess.Popen) -> None:
    for _ in range(120):
        if server.poll() is not None:
            raise RuntimeError("The test server stopped during start-up.")
        try:
            httpx.get(f"{url}/api/me")
            return
        except httpx.TransportError:
            time.sleep(0.5)
    raise RuntimeError("The test server did not start.")


def _one_user(url: str, cookies: dict, pages: dict[str, str], until: float) -> list[tuple[str, float, bool]]:
    """Open the pages in turn without a pause, which is harder on the server than a real person."""
    results = []
    with httpx.Client(base_url=url, cookies=cookies, timeout=60) as client:
        while time.perf_counter() < until:
            for name, path in pages.items():
                start = time.perf_counter()
                try:
                    ok = client.get(path).status_code == 200
                except httpx.HTTPError:
                    ok = False
                results.append((name, time.perf_counter() - start, ok))
    return results


def _summary(results: list[tuple[str, float, bool]], seconds: float) -> dict:
    def times(rows):
        ms = np.array([t for _, t, _ in rows]) * 1000
        return {"median_ms": round(float(np.median(ms))), "p95_ms": round(float(np.percentile(ms, 95)))}

    names = dict.fromkeys(name for name, _, _ in results)
    return {
        "requests": len(results),
        "failed": sum(not ok for _, _, ok in results),
        "requests_per_second": round(len(results) / seconds, 1),
        **times(results),
        "pages": {name: times([r for r in results if r[0] == name]) for name in names},
    }


def run(database: Path, password: str) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        copy = Path(folder) / "load.db"
        shutil.copy(database, copy)
        port = _free_port()
        url = f"http://127.0.0.1:{port}"
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "--factory", "app.main:create_app"]
            + ["--port", str(port), "--log-level", "warning"],
            cwd=Path(__file__).resolve().parents[1],
            env={**os.environ, "DATABASE_URL": f"sqlite:///{copy.as_posix()}"},
        )
        try:
            _wait_until_ready(url, server)
            with httpx.Client(base_url=url, timeout=60) as client:
                login = client.post("/api/login", json={"username": "danisman", "password": password})
                login.raise_for_status()
                course = client.get("/api/courses").json()[0]["id"]
                listed = client.get(f"/api/courses/{course}/students", params={"week": WEEK}).json()
                pages = {
                    "overview": f"/api/courses/{course}/overview?week={WEEK}",
                    "student_list": f"/api/courses/{course}/students?week={WEEK}",
                    "student_detail": f"/api/students/{listed[0]['id']}?week={WEEK}",
                }
                cookies = dict(client.cookies)
            levels = {}
            for users in USER_COUNTS:
                start = time.perf_counter()
                with ThreadPoolExecutor(users) as pool:
                    jobs = [
                        pool.submit(_one_user, url, cookies, pages, start + SECONDS) for _ in range(users)
                    ]
                    results = [row for job in jobs for row in job.result()]
                levels[str(users)] = _summary(results, time.perf_counter() - start)
        finally:
            server.terminate()
            server.wait()
    return {
        "note": "One local server process with SQLite. Client and server share one computer. "
        "Users send requests without pauses.",
        "machine": {"system": platform.platform(), "logical_cpus": os.cpu_count()},
        "seconds_per_level": SECONDS,
        "concurrent_users": levels,
    }
