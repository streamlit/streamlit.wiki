"""Verify the stale st.vega_lite_chart repro: bump the seed and compare chart pixels."""

from __future__ import annotations

import asyncio
import hashlib
import os
import signal
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def main() -> None:
    port = free_port()
    proc = subprocess.Popen(
        [
            "uv",
            "run",
            "streamlit",
            "run",
            str(HERE / "stale_vega_repro_app.py"),
            "--server.headless=true",
            f"--server.port={port}",
            "--global.developmentMode=false",
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        for _ in range(120):
            try:
                with urllib.request.urlopen(
                    f"http://localhost:{port}/_stcore/health", timeout=1
                ):
                    break
            except OSError:
                time.sleep(0.5)
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            page = await browser.new_page(viewport={"width": 1200, "height": 900})
            await page.goto(f"http://localhost:{port}")
            chart = page.locator('[data-testid="stVegaLiteChart"]').first
            await page.get_by_text("first y value").wait_for()
            await asyncio.sleep(2)
            before_text = await page.get_by_text("first y value").text_content()
            before = await chart.screenshot()
            await page.get_by_role("button", name="Increment").first.click()
            await page.wait_for_function(
                "t => !document.body.innerText.includes(t)",
                arg=before_text,
                timeout=30_000,
            )
            await asyncio.sleep(2)
            after_text = await page.get_by_text("first y value").text_content()
            after = await chart.screenshot()
            same = hashlib.sha1(before).digest() == hashlib.sha1(after).digest()
            print(
                f"{before_text!r} -> {after_text!r}; chart pixels {'UNCHANGED (stale)' if same else 'changed'}"
            )
            await browser.close()
    finally:
        os.killpg(proc.pid, signal.SIGTERM)


asyncio.run(main())
