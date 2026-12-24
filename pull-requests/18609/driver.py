"""Click the repro app fast, record every WebSocket frame, and print a decoded trace.

Usage: uv run python work-tmp/bug-17265/driver.py URL OUT_PREFIX [--seconds N] [--noclick] [--touch FILE]
"""

import argparse
import base64
import random
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from streamlit.proto.BackMsg_pb2 import BackMsg
from streamlit.proto.ForwardMsg_pb2 import ForwardMsg

INIT = """
localStorage.setItem('loglevel:ForwardMessageCache', 'INFO');
window.__trace = [];
const b64 = buf => { const u = new Uint8Array(buf); let s=''; for (let i=0;i<u.length;i+=8192) s += String.fromCharCode.apply(null, u.subarray(i,i+8192)); return btoa(s) };
const push = (k, d) => window.__trace.push([performance.now(), k, d]);
const NativeWS = window.WebSocket;
window.WebSocket = class extends NativeWS {
  constructor(...a) { super(...a); this.addEventListener('message', e => push('recv', b64(e.data))); this.addEventListener('close', () => push('close','')) }
  send(d) { push('send', b64(d.slice ? d.slice() : d)); return super.send(d) }
};
for (const lvl of ['info','log','error','warn']) { const o = console[lvl]; console[lvl] = (...a) => { const t = a.map(String).join(' '); if (/ForwardMsg/.test(t)) push('cache', t); o.apply(console, a) } }
"""


def describe(kind: str, data: str) -> str | None:
    if kind in ("cache", "close"):
        return f"{kind.upper():5} {data[:150]}"
    raw = base64.b64decode(data)
    if kind == "send":
        m = BackMsg.FromString(raw)
        if m.WhichOneof("type") != "rerun_script":
            return None
        r = m.rerun_script
        extra = f" fragment={r.fragment_id[:6]}" if r.fragment_id else ""
        return f"SEND  rerun advertised={sorted(h[:6] for h in r.cached_message_hashes)}{extra}"
    f = ForwardMsg.FromString(raw)
    t = f.WhichOneof("type")
    run = f.metadata.run.script_run_id[:6]
    if t == "new_session":
        return f"RECV  new_session run={run}"
    if t == "script_finished":
        return f"RECV  script_finished run={run} {ForwardMsg.ScriptFinishedStatus.Name(f.script_finished)}"
    if t == "ref_hash":
        return f"RECV  ref_hash {f.ref_hash[:6]}"
    if t == "delta" and f.metadata.cacheable:
        return f"RECV  full message {f.hash[:6]} (cacheable)"
    if t == "delta" and f.delta.new_element.WhichOneof("type") == "markdown":
        return f"RECV  markdown {f.delta.new_element.markdown.body!r}"
    return None


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("url")
    p.add_argument("out")
    p.add_argument("--seconds", type=float, default=90)
    p.add_argument("--noclick", action="store_true")
    p.add_argument("--touch-every", type=float, default=0.5)
    p.add_argument("--touch", help="Source file to rewrite about once a second")
    p.add_argument("--min", type=float, default=0.2)
    p.add_argument("--max", type=float, default=0.5)
    a = p.parse_args()
    rnd = random.Random(1)
    with sync_playwright() as pw:
        page = pw.chromium.launch().new_page()
        page.add_init_script(INIT)
        page.goto(a.url)
        page.get_by_role("button", name="tick").wait_for()
        start, clicks, missed = time.time(), 0, False
        last_touch = start
        while time.time() - start < a.seconds:
            if page.evaluate("window.__trace.some(t => /MISS/.test(t[2]))") or page.get_by_text("ForwardMsg MISS").count():
                missed = True
                break
            try:
                if not a.noclick:
                    page.get_by_role("button", name="tick").click(timeout=1500, no_wait_after=True)
                    clicks += 1
            except Exception as e:
                print("click failed", str(e)[:80])
            if a.touch and time.time() - last_touch > a.touch_every:
                f = Path(a.touch)
                f.write_text(f.read_text().split("# touched")[0] + f"# touched {time.time()}\n")
                last_touch = time.time()
            page.wait_for_timeout(rnd.uniform(a.min, a.max) * 1000)
        page.wait_for_timeout(700)
        trace = page.evaluate("window.__trace")
        body = page.locator("body").inner_text()
        missed = missed or "ForwardMsg MISS" in body
        page.screenshot(path=a.out + ".png")
        lines = [f"{t:9.1f} {d}" for t, k, v in trace if (d := describe(k, v))]
        Path(a.out + ".trace.txt").write_text("\n".join(lines))
        peak = max((len(d.split("[")[1].split(",")) for *_ , d in [(0, x) for x in lines] if "advertised=[" in d), default=0)
        print(f"MISS={missed} clicks={clicks} after {time.time() - start:.1f}s peak_advertised={peak}")


if __name__ == "__main__":
    main()
