"""Installable-app files (manifest, icons, service worker) and the offline behaviour."""

import functools
import json
import re
import shutil
import struct
import threading
from datetime import date
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from shaucha.astro import TithiEngine
from shaucha.builder import build_tithi_timeline
from shaucha.config import Location
from shaucha.export import render_listen

from .fakes import FixedSun, MeeusEphemeris

WEB = Path(__file__).resolve().parent.parent / "web"
GENERATED = {"listen.html", "index.html"}          # written by main.py, not committed


def png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", head[16:24])


def test_manifest_is_installable():
    m = json.loads((WEB / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert m["display"] == "standalone" and m["start_url"] == "./listen.html" and m["lang"] == "uk" and m["name"]
    sizes = {i["sizes"]: i["src"] for i in m["icons"]}
    assert {"192x192", "512x512"} <= set(sizes)
    for size, src in sizes.items():
        w = int(size.split("x")[0])
        assert png_size(WEB / src) == (w, w)
    assert png_size(WEB / "icon-180.png") == (180, 180)           # apple-touch-icon


def test_listen_page_links_to_existing_files():
    html = (WEB / "listen_template.html").read_text(encoding="utf-8")
    for href in re.findall(r'<link rel="[^"]*" href="([^"]+)"', html):
        assert (WEB / href).exists(), href
    assert 'rel="apple-touch-icon"' in html and 'name="apple-mobile-web-app-capable"' in html
    assert "https://" not in html and "http://" not in html         # nothing external: must work offline


def test_service_worker_precaches_only_files_that_will_exist():
    js = (WEB / "sw.js").read_text(encoding="utf-8")
    assets = re.search(r"const ASSETS = \[(.*?)\]", js, re.S).group(1)
    for name in re.findall(r'"\./([^"]*)"', assets):
        assert name == "" or name in GENERATED or (WEB / name).exists(), name


@pytest.fixture
def site(tmp_path):
    tl = build_tithi_timeline(start=date(2026, 10, 26), days=75, location=Location(),
                              engine=TithiEngine(MeeusEphemeris()), sun=FixedSun())
    root = tmp_path / "site"
    root.mkdir()
    render_listen(tl, Location(), root / "listen.html")
    (root / "index.html").write_text("<!doctype html><title>index</title>", encoding="utf-8")
    for name in ("sw.js", "manifest.webmanifest", "icon-180.png", "icon-192.png", "icon-512.png"):
        shutil.copy(WEB / name, root / name)
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(root))
    handler.log_message = lambda *a, **k: None
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_works_offline_after_first_visit(site):
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    try:
        try:
            browser = pw.chromium.launch()
        except Exception as exc:
            pytest.skip(f"no Playwright browser: {exc}")
        context = browser.new_context()
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{site}/listen.html?now=2026-12-09%2014:07:00")
        page.wait_for_selector("#num")
        page.wait_for_function("navigator.serviceWorker && navigator.serviceWorker.controller", timeout=8000)
        online_number = page.inner_text("#num")
        page.wait_for_timeout(500)                                  # let the precache finish

        context.set_offline(True)                                   # no network from here on
        page.reload()
        page.wait_for_selector("#num")
        assert page.inner_text("#num") == online_number
        page.goto(f"{site}/listen.html")                            # other query string, still served from the cache
        page.wait_for_selector("#num")
        assert page.inner_text("#badge") != "" and errors == []
        browser.close()
    finally:
        pw.stop()
