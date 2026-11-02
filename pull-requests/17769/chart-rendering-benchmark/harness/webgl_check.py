"""Print the WebGL renderer string for a few Chromium launch configurations."""

from __future__ import annotations

import asyncio
import sys

from playwright.async_api import async_playwright

JS = """() => {
  const c = document.createElement('canvas');
  const gl = c.getContext('webgl2') || c.getContext('webgl');
  if (!gl) return 'no webgl';
  const ext = gl.getExtension('WEBGL_debug_renderer_info');
  return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) + ' | ' + gl.getParameter(ext.UNMASKED_VENDOR_WEBGL) : gl.getParameter(gl.RENDERER);
}"""

GPU_ARGS = ["--use-angle=metal", "--ignore-gpu-blocklist"]

CONFIGS = {
    "shell-default": {"headless": True},
    "shell-gpu": {"headless": True, "args": [*GPU_ARGS, "--enable-gpu"]},
    "chromium-newheadless": {"headless": True, "channel": "chromium", "args": GPU_ARGS},
    "chromium-newheadless-plain": {"headless": True, "channel": "chromium"},
    "chrome-newheadless": {"headless": True, "channel": "chrome", "args": GPU_ARGS},
}


async def main() -> None:
    names = sys.argv[1:] or list(CONFIGS)
    async with async_playwright() as p:
        for name in names:
            try:
                browser = await p.chromium.launch(**CONFIGS[name])
                page = await browser.new_page()
                r = await page.evaluate(JS)
                print(f"{name}: {browser.version} :: {r}")
                await browser.close()
            except Exception as e:
                print(f"{name}: ERROR {e!s:.200}")


asyncio.run(main())
