"""Headless screenshots of the page: the first screen after it plays, then every step; desktop and phone.

    python scripts/shoot.py OUT_DIR
"""
import functools
import http.server
import os
import socket
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


handler = functools.partial(Quiet, directory=os.path.join(ROOT, "web"))
srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
errors, overflow, cut = [], [], []
with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    for name, size in (("desk", {"width": 1280, "height": 820}), ("phone", {"width": 390, "height": 844})):
        ctx = b.new_context(viewport=size, device_scale_factor=1)
        page = ctx.new_page()
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{port}/")          # first screen: plays once by itself
        page.wait_for_timeout(2500)
        page.screenshot(path=os.path.join(out, f"{name}-0-moving.png"))
        page.wait_for_timeout(3500)
        page.screenshot(path=os.path.join(out, f"{name}-0-first.png"))
        for i in range(1, 6):
            page.goto(f"http://127.0.0.1:{port}/?step={i}")
            page.wait_for_timeout(1200)
            page.screenshot(path=os.path.join(out, f"{name}-{i}.png"), full_page=(name == "phone"))
            w = page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
            if w[0] > w[1]:
                overflow.append((name, i, w))
            if name == "desk" and page.evaluate("document.getElementById('rail').getBoundingClientRect().bottom > innerHeight"):
                cut.append(i)
        ctx.close()
    b.close()
srv.shutdown()
print("errors:", errors or "none")
print("sideways scroll:", overflow or "none")
print("desktop steps that need scrolling:", cut or "none")
