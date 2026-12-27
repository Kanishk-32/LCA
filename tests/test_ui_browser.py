from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from typing import Any, Iterator
import zipfile

import pytest
from websockets.sync.client import connect as ws_connect

_ROOT_DIR = Path(__file__).resolve().parents[1]


def _http_get_json_status(host: str, port: int, path: str, timeout: float = 2.0) -> tuple[int, bytes]:
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, resp.read()
    finally:
        conn.close()


def _find_chrome_binary() -> str | None:
    candidates = [
        os.environ.get("CHROME_BIN"),
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ]
    for cand in candidates:
        if cand and Path(cand).exists():
            return cand
    return None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class _BrowserSession:
    """Minimal headless Chrome DevTools Protocol driver for end-to-end UI tests."""

    def __init__(self, chrome_bin: str) -> None:
        self.user_data_dir = tempfile.mkdtemp(prefix="ecolens_ui_chrome_")
        self.proc = subprocess.Popen(
            [
                chrome_bin,
                "--headless",
                "--no-sandbox",
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--disable-background-networking",
                "--no-first-run",
                "--no-default-browser-check",
                "--window-size=1440,960",
                "--remote-debugging-port=0",
                f"--user-data-dir={self.user_data_dir}",
                "about:blank",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        ws_browser_url = self._wait_for_devtools_ws()
        self._browser_ws = ws_connect(ws_browser_url, max_size=16 * 1024 * 1024)
        self._msg_id = 0
        self.exceptions: list[str] = []

        target_res = self._cmd_browser("Target.createTarget", {"url": "about:blank"})
        target_id = target_res["targetId"]
        devtools_port = int(ws_browser_url.split(":")[2].split("/")[0])
        _, targets_json = _http_get_json_status("127.0.0.1", devtools_port, "/json/list", timeout=5.0)
        pages = json.loads(targets_json.decode("utf-8"))
        page_ws_url = next(
            p["webSocketDebuggerUrl"] for p in pages if p.get("id") == target_id
        )
        self._ws = ws_connect(page_ws_url, max_size=16 * 1024 * 1024)
        self._cmd("Page.enable")
        self._cmd("Runtime.enable")

    def _wait_for_devtools_ws(self) -> str:
        assert self.proc.stderr is not None
        deadline = time.time() + 15.0
        lines: list[str] = []
        while time.time() < deadline:
            line = self.proc.stderr.readline()
            if not line:
                if self.proc.poll() is not None:
                    break
                time.sleep(0.05)
                continue
            lines.append(line)
            match = re.search(r"DevTools listening on (ws://\S+)", line)
            if match:
                return match.group(1)
        raise RuntimeError(f"Headless Chrome failed to open DevTools socket: {''.join(lines)}")

    def _cmd_browser(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._msg_id += 1
        cid = self._msg_id
        self._browser_ws.send(json.dumps({"id": cid, "method": method, "params": params or {}}))
        while True:
            raw = self._browser_ws.recv(timeout=10)
            msg = json.loads(raw)
            if msg.get("id") == cid:
                if "error" in msg:
                    raise RuntimeError(f"CDP browser error in {method}: {msg['error']}")
                return msg.get("result", {})

    def _handle_event(self, msg: dict[str, Any]) -> None:
        if msg.get("method") == "Runtime.exceptionThrown":
            details = msg.get("params", {}).get("exceptionDetails", {})
            text = details.get("exception", {}).get("description") or details.get("text") or str(details)
            self.exceptions.append(text)

    def _cmd(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._msg_id += 1
        cid = self._msg_id
        self._ws.send(json.dumps({"id": cid, "method": method, "params": params or {}}))
        deadline = time.time() + 15.0
        while time.time() < deadline:
            raw = self._ws.recv(timeout=15)
            msg = json.loads(raw)
            if msg.get("id") == cid:
                if "error" in msg:
                    raise RuntimeError(f"CDP error in {method}: {msg['error']}")
                return msg.get("result", {})
            self._handle_event(msg)
        raise TimeoutError(f"CDP call {method} timed out")

    def goto(self, url: str) -> None:
        self._cmd("Page.navigate", {"url": url})
        self.wait_for("document.readyState === 'complete'")

    def eval_js(self, expr: str) -> Any:
        res = self._cmd(
            "Runtime.evaluate",
            {
                "expression": expr,
                "returnByValue": True,
                "awaitPromise": True,
            },
        )
        if "exceptionDetails" in res:
            desc = res["exceptionDetails"].get("exception", {}).get("description") or str(res["exceptionDetails"])
            raise AssertionError(f"Browser JS evaluation error: {desc}")
        return res.get("result", {}).get("value")

    def wait_for(self, predicate_js: str, timeout: float = 12.0) -> Any:
        deadline = time.time() + timeout
        last_val = None
        while time.time() < deadline:
            last_val = self.eval_js(f"Boolean({predicate_js})")
            if last_val:
                return True
            time.sleep(0.08)
        raise AssertionError(f"Timed out waiting for browser condition: {predicate_js} (last={last_val})")

    def click(self, selector: str) -> None:
        self.wait_for(f"document.querySelector({json.dumps(selector)})")
        self.eval_js(f"document.querySelector({json.dumps(selector)}).click()")

    def drag(self, x1: float, y1: float, x2: float, y2: float) -> None:
        self._cmd("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x1, "y": y1, "button": "left", "clickCount": 1})
        self._cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": (x1 + x2) / 2, "y": (y1 + y2) / 2, "button": "left"})
        self._cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x2, "y": y2, "button": "left"})
        self._cmd("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x2, "y": y2, "button": "left", "clickCount": 1})

    def close(self) -> None:
        for sock in (getattr(self, "_ws", None), getattr(self, "_browser_ws", None)):
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        shutil.rmtree(self.user_data_dir, ignore_errors=True)


def _has_local_database_bundle(data_dir: Path) -> bool:
    db_dir = data_dir / "databases"
    packs_dir = data_dir / "packs"
    has_zip = db_dir.exists() and any(p.suffix.lower() == ".zip" for p in db_dir.iterdir())
    has_pack = (packs_dir / "ecolens_pack.sqlite").exists() or (packs_dir / "ecolens_pack.sqlite.gz").exists()
    return has_zip or has_pack


def _create_ci_synth_data_dir() -> tempfile.TemporaryDirectory[str]:
    """Create an isolated data dir with a tiny EcoSpold zip when CI omits gitignored DB archives."""
    tmp = tempfile.TemporaryDirectory(prefix="ecolens_ui_data_")
    data_dir = Path(tmp.name)
    for sub in ("starter", "templates", "agent"):
        src = _ROOT_DIR / "data" / sub
        if src.exists():
            shutil.copytree(src, data_dir / sub)
    db_dir = data_dir / "databases"
    db_dir.mkdir(parents=True, exist_ok=True)
    elec_xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<ecoSpold xmlns="http://www.EcoInvent.org/EcoSpold01">'
        '<dataset number="1" generator="ci-test"><metaInformation><processInformation>'
        '<referenceFunction name="Electricity, medium voltage" unit="kWh" amount="1.0" category="Energy" subCategory="Grid"/>'
        '<geography location="IN"/>'
        '<technology text="Grid mix"/><timePeriod startDate="2024-01-01" endDate="2026-12-31"/>'
        '<dataSetInformation generalComment="CI synthetic process"/>'
        '</processInformation></metaInformation><flowData>'
        '<exchange number="1" name="Electricity, medium voltage" unit="kWh" meanValue="1.0" category="Energy" subCategory="Grid"><outputGroup>0</outputGroup></exchange>'
        '<exchange number="2" name="Carbon dioxide, fossil" unit="kg" meanValue="0.82" category="air" subCategory="unspecified"><outputGroup>4</outputGroup></exchange>'
        '</flowData></dataset></ecoSpold>'
    ).encode("utf-8")
    urea_xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<ecoSpold xmlns="http://www.EcoInvent.org/EcoSpold01">'
        '<dataset number="2" generator="ci-test"><metaInformation><processInformation>'
        '<referenceFunction name="Urea, as N, at plant" unit="kg" amount="1.0" category="Chemicals" subCategory="Fertilizers"/>'
        '<geography location="IN"/>'
        '<technology text="Synthesis"/><timePeriod startDate="2024-01-01" endDate="2026-12-31"/>'
        '<dataSetInformation generalComment="CI synthetic process"/>'
        '</processInformation></metaInformation><flowData>'
        '<exchange number="1" name="Urea, as N, at plant" unit="kg" meanValue="1.0" category="Chemicals" subCategory="Fertilizers"><outputGroup>0</outputGroup></exchange>'
        '<exchange number="2" name="Electricity, medium voltage" unit="kWh" meanValue="1.8" category="Energy" subCategory="Grid" location="IN"><inputGroup>5</inputGroup></exchange>'
        '<exchange number="3" name="Carbon dioxide, fossil" unit="kg" meanValue="1.35" category="air" subCategory="unspecified"><outputGroup>4</outputGroup></exchange>'
        '</flowData></dataset></ecoSpold>'
    ).encode("utf-8")
    with zipfile.ZipFile(db_dir / "ci_synth_bafu.zip", "w") as zf:
        zf.writestr("ecoSpold files/process_0001.xml", elec_xml)
        zf.writestr("ecoSpold files/process_0002.xml", urea_xml)
    return tmp


@pytest.fixture(scope="module")
def live_server_url() -> Iterator[str]:
    port = _free_port()
    env = dict(os.environ)
    active_data_dir = Path(env["ECOLENS_DATA_DIR"]) if env.get("ECOLENS_DATA_DIR") else (_ROOT_DIR / "data")
    synth_tmp = None if _has_local_database_bundle(active_data_dir) else _create_ci_synth_data_dir()
    if synth_tmp is not None:
        env["ECOLENS_DATA_DIR"] = synth_tmp.name
    env.setdefault("ECOLENS_LOG_LEVEL", "WARNING")

    # Write stderr to a temp file rather than an unread PIPE: Round 4's JSON access
    # logger writes to stderr, which fills a 64 KB pipe buffer and deadlocks uvicorn.
    stderr_log = tempfile.TemporaryFile(mode="w+b")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "api.index:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(_ROOT_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=stderr_log,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.time() + 15.0
        while time.time() < deadline:
            try:
                status, _ = _http_get_json_status("127.0.0.1", port, "/api/health", timeout=1.0)
                if status == 200:
                    break
            except Exception:
                if proc.poll() is not None:
                    stderr_log.seek(0)
                    out = stderr_log.read().decode("utf-8", errors="replace")
                    raise RuntimeError(f"Live server failed to start: {out}")
                time.sleep(0.1)
        else:
            raise TimeoutError("Timed out waiting for live EcoLens server /api/health")
        yield base_url
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        stderr_log.close()
        if synth_tmp is not None:
            synth_tmp.cleanup()


@pytest.fixture
def browser() -> Iterator[_BrowserSession]:
    chrome_bin = _find_chrome_binary()
    if chrome_bin is None:
        if os.environ.get("CI"):
            pytest.fail("Chrome/Chromium binary not found in CI environment")
        pytest.skip("Local Chrome/Chromium binary not available")
    session = _BrowserSession(chrome_bin)
    try:
        yield session
    finally:
        session.close()


def test_landing_page_loads_structures_and_templates_in_browser(
    live_server_url: str,
    browser: _BrowserSession,
) -> None:
    browser.goto(f"{live_server_url}/index.html")
    browser.wait_for("document.querySelectorAll('.starter-grid .card, #starting-structures button, #starter-templates button').length > 0 || document.querySelector('#btn-try-demo')")
    title = browser.eval_js("document.title")
    assert "EcoLens" in title
    has_demo_cta = browser.eval_js("Boolean(document.querySelector('#btn-try-demo'))")
    assert has_demo_cta is True
    browser.wait_for("Boolean(document.querySelector('.site-brand-mark img')?.complete)")
    assert browser.eval_js("document.querySelector('.site-brand-mark img')?.naturalWidth > 0") is True
    assert browser.eval_js("Boolean(document.querySelector('#btn-download-dmg') && document.querySelector('#btn-download-win'))") is True
    browser.wait_for("(document.querySelector('#btn-download-win')?.getAttribute('href') || '').includes('EcoLens-2.2.0-win-x64.exe')")
    assert browser.eval_js("document.querySelector('#btn-download-win')?.getAttribute('aria-disabled')") is None
    browser.click("#tab-install-win")
    assert browser.eval_js("!document.querySelector('#install-steps-win').classList.contains('hidden')") is True
    assert browser.eval_js("document.querySelector('#install-steps-mac').classList.contains('hidden')") is True

    # Verify Revolving Earth canvas, Industry Showcase chapter + image switching (no Pause button), Use Cases CTA, and Light Mode
    assert browser.eval_js("Boolean(document.querySelector('#hero canvas'))") is True
    assert browser.eval_js("document.querySelector('#hero').textContent.includes('Use Cases')") is True
    assert browser.eval_js("document.querySelector('#hero').textContent.includes('Watch Reel')") is False
    assert browser.eval_js("document.querySelector('#use-case-reel button[aria-label*=\"Pause\"]') === null") is True
    browser.eval_js("Array.from(document.querySelectorAll('#use-case-reel button')).find(b => b.textContent.includes('Renewables')).click()")
    browser.wait_for("document.querySelector('#use-case-reel h3').textContent.includes('Solar, Wind')")
    browser.wait_for("(document.querySelectorAll('#use-case-reel img')[document.querySelectorAll('#use-case-reel img').length - 1]?.getAttribute('src') || '').includes('hero-renewable.jpg')")
    browser.eval_js("Array.from(document.querySelectorAll('#use-case-reel button')).find(b => b.textContent.includes('Mass Timber')).click()")
    browser.wait_for("document.querySelector('#use-case-reel h3').textContent.includes('Cross-Laminated Timber')")
    browser.wait_for("(document.querySelectorAll('#use-case-reel img')[document.querySelectorAll('#use-case-reel img').length - 1]?.getAttribute('src') || '').includes('reel-construction.jpg')")
    browser.eval_js("document.querySelector('#product-anatomy button[aria-label*=\"Front Permanent-Magnet\"]').click()")
    browser.wait_for("document.querySelector('#product-anatomy h3').textContent.includes('Front Permanent-Magnet')")
    browser.eval_js("Array.from(document.querySelectorAll('#product-anatomy [role=\"tab\"]')).find(b => b.textContent.includes('Renewables & Grid')).click()")
    browser.wait_for("document.querySelector('#product-anatomy h3').textContent.includes('Solar PV')")

    # Verify Light Mode changes content surface (#workspace-dock) to Botanical Stone (#f4f3eb -> rgb(244, 243, 235))
    # while keeping the AAA dark cinema Hero unchanged
    browser.eval_js("Array.from(document.querySelectorAll('header button')).find(b => b.textContent.trim() === 'Light').click()")
    assert browser.eval_js("document.documentElement.getAttribute('data-theme')") == "light"
    assert browser.eval_js("getComputedStyle(document.querySelector('#workspace-dock')).backgroundColor") == "rgb(244, 243, 235)"

    # Verify custom Minimal Leaf Pointer cursor mounts on front page and stays off workspace canvas (/app.html)
    assert browser.eval_js("Boolean(document.querySelector('.leaf-cursor-ptr'))") is True
    assert browser.eval_js("document.documentElement.classList.contains('has-leaf-cursor')") is True

    # Verify clicking Blank Canvas clears all nodes & resets to default
    browser.click("#btn-new-blank")
    browser.wait_for("window.location.pathname.endsWith('/app.html') && window.__ECOLENS_READY__ === true")
    assert browser.eval_js("document.querySelectorAll('#canvas-nodes-layer .flow-node').length") == 0
    assert browser.eval_js("document.querySelector('#project-name-input')?.value") == "Untitled LCA Project"
    assert browser.eval_js("document.querySelector('.leaf-cursor-ptr') === null") is True
    assert browser.eval_js("document.documentElement.classList.contains('has-leaf-cursor')") is False

    assert not browser.exceptions


def test_workspace_blueprints_scopes_calculate_ef_recipe_and_views_in_browser(
    live_server_url: str,
    browser: _BrowserSession,
) -> None:
    browser.goto(f"{live_server_url}/app.html?blueprint=cradle_to_gate")
    browser.wait_for("Boolean(document.querySelector('.brand-mark img')?.complete)")
    assert browser.eval_js("document.querySelector('.brand-mark img')?.naturalWidth > 0") is True
    browser.wait_for("window.__ECOLENS_READY__ === true")
    browser.wait_for("document.querySelectorAll('#canvas-nodes-layer .flow-node').length >= 4")
    browser.wait_for("document.querySelectorAll('#library-panel .palette-item').length >= 10")
    browser.wait_for("document.getElementById('checks-summary').textContent.includes('Ready to calculate')")

    # Inspect Project Settings impact methods dropdown: must include IPCC AR6, EF v3.1, and ReCiPe 2016
    method_ids = browser.eval_js(
        "Array.from(document.querySelectorAll('#prop-method option')).map(o => o.value)"
    )
    assert "gwp100_ar6" in method_ids
    assert "ef31_acidification" in method_ids
    assert "recipe2016_climate_change" in method_ids

    # Click Calculate and inspect Results screen for Scope 1, Scope 2, Scope 3 & Multi-Category EF/ReCiPe
    browser.click("#btn-calculate")
    browser.wait_for("!document.getElementById('results-overlay').classList.contains('hidden')")
    browser.wait_for("document.getElementById('results-overlay').textContent.includes('Scope 1')")

    results_text = browser.eval_js("document.getElementById('results-overlay').textContent")
    assert "Total Result:" in results_text
    assert "Scope 1 • Direct On-Site" in results_text
    assert "Scope 2 • Purchased Energy" in results_text
    assert "Scope 3 • Value Chain" in results_text
    s1_section = results_text.split("Scope 1 • Direct On-Site")[1].split("Scope 2 • Purchased Energy")[0]
    s3_section = results_text.split("Scope 3 • Value Chain")[1].split("MULTI-CATEGORY")[0] if "MULTI-CATEGORY" in results_text else results_text.split("Scope 3 • Value Chain")[1]
    assert "0.0% of footprint" not in s1_section
    assert "0.0% •" not in s3_section
    assert "EF v3.1" in results_text
    assert "ReCiPe 2016" in results_text

    # Verify Sankey Diagram and Show the Math views render cleanly in browser
    browser.click('[data-res-tab="sankey"]')
    browser.wait_for("document.querySelectorAll('#results-tab-body svg').length >= 1")
    browser.click('[data-res-tab="explain"]')
    browser.wait_for("document.getElementById('results-tab-body').textContent.includes('s = A^-1 f')")
    assert not browser.exceptions


def test_avoided_credit_negative_scaling_and_zero_factor_warning_in_browser(
    live_server_url: str,
    browser: _BrowserSession,
) -> None:
    browser.goto(f"{live_server_url}/app.html?blueprint=cradle_to_gate")
    browser.wait_for("window.__ECOLENS_READY__ === true")
    browser.wait_for("document.querySelectorAll('[data-edge-index=\"0\"]').length >= 1")

    # Select first edge (raw_input -> core_process) and mark it as an avoided/substitution credit
    browser.click('[data-edge-index="0"].edge-pill')
    browser.wait_for("Boolean(document.getElementById('prop-edge-avoided'))")
    browser.eval_js(
        "(() => { const el = document.getElementById('prop-edge-avoided'); el.checked = true; el.dispatchEvent(new Event('change')); })()"
    )
    browser.wait_for("document.querySelector('[data-edge-index=\"0\"].edge-pill').textContent.includes('↩ -')")

    browser.click("#btn-calculate")
    browser.wait_for("!document.getElementById('results-overlay').classList.contains('hidden')")
    browser.wait_for("document.getElementById('results-overlay').textContent.includes('negative scaling')")
    credit_text = browser.eval_js("document.getElementById('results-overlay').innerText")
    assert "Substitution / recycling credits active (negative scaling)" in credit_text
    assert "• Credit" in credit_text

    # Return to canvas, switch impact method to EF v3.1 Acidification (co2_fossil is uncharacterized -> warning!)
    browser.click("#btn-back-to-canvas")
    browser.click("#btn-clear-selection")
    browser.wait_for("Boolean(document.getElementById('prop-method'))")
    browser.eval_js(
        "(() => { const el = document.getElementById('prop-method'); el.value = 'ef31_acidification'; el.dispatchEvent(new Event('change')); })()"
    )
    browser.click("#btn-calculate")
    browser.wait_for("document.getElementById('results-overlay').textContent.includes('EF v3.1 Acidification')")
    warn_text = browser.eval_js("document.getElementById('results-overlay').innerText")
    assert "⚠" in warn_text
    assert "characterization factor" in warn_text
    assert not browser.exceptions


def test_databases_modal_layout_and_database_filter_in_browser(
    live_server_url: str,
    browser: _BrowserSession,
) -> None:
    browser.goto(f"{live_server_url}/app.html?blueprint=cradle_to_gate")
    browser.wait_for("window.__ECOLENS_READY__ === true")

    browser.click("#btn-databases")
    browser.wait_for("document.querySelectorAll('#db-process-list .db-proc-row').length > 0")

    # Sources strip starts collapsed so the split explorer keeps full height
    metrics = browser.eval_js(
        """(() => {
          const split = document.querySelector('.db-split')?.getBoundingClientRect();
          const list = document.querySelector('.db-list-pane')?.getBoundingClientRect();
          const detail = document.querySelector('.db-detail-pane')?.getBoundingClientRect();
          const strip = document.querySelector('#db-sources-strip');
          const dbOpts = document.querySelectorAll('#db-filter-db option').length;
          return {
            splitH: split ? split.height : 0,
            listH: list ? list.height : 0,
            detailH: detail ? detail.height : 0,
            stripHidden: strip ? strip.classList.contains('hidden') : false,
            dbOpts,
          };
        })()"""
    )
    assert metrics["stripHidden"] is True
    assert metrics["splitH"] >= 280
    assert metrics["listH"] >= 280
    assert metrics["detailH"] >= 280
    assert metrics["dbOpts"] >= 2

    # Expanding sources stays bounded and keeps the split pane tall
    browser.click("#db-sources-toggle")
    browser.wait_for("!document.querySelector('#db-sources-strip').classList.contains('hidden')")
    expanded = browser.eval_js(
        """(() => {
          const shell = document.querySelector('.db-sources-shell')?.getBoundingClientRect();
          const split = document.querySelector('.db-split')?.getBoundingClientRect();
          return { shellH: shell ? shell.height : 0, splitH: split ? split.height : 0 };
        })()"""
    )
    assert expanded["shellH"] <= 220
    assert expanded["splitH"] >= 240

    # Filtering by database updates the process list cleanly
    target_db = browser.eval_js(
        "Array.from(document.querySelectorAll('#db-filter-db option')).find(o => o.value)?.value || ''"
    )
    assert target_db
    browser.eval_js(
        f"(() => {{ const s = document.getElementById('db-filter-db'); s.value = {json.dumps(target_db)}; s.dispatchEvent(new Event('change')); }})()"
    )
    browser.wait_for("document.querySelectorAll('#db-process-list .db-proc-row').length > 0")
    row_dbs = browser.eval_js(
        "Array.from(document.querySelectorAll('#db-process-list .db-proc-row')).map(el => el.dataset.dbId)"
    )
    assert row_dbs and all(d == target_db for d in row_dbs)
    overflow_check = browser.eval_js(
        """(() => {
          const list = document.querySelector('#db-process-list');
          const detail = document.querySelector('#db-detail-pane');
          return {
            listOverflow: list.scrollWidth > list.clientWidth + 1,
            detailOverflow: detail.scrollWidth > detail.clientWidth + 1,
          };
        })()"""
    )
    assert overflow_check["listOverflow"] is False
    assert overflow_check["detailOverflow"] is False

    # Open "+ Download / Upload DB" panel and verify catalog loads without errors
    browser.click("#db-btn-download-db")
    browser.wait_for("document.querySelectorAll('#db-catalog-list .db-catalog-row').length >= 1")

    # Open "+ New Process", create a custom process, then clean it up with Delete
    browser.click("#db-btn-new-process")
    browser.wait_for("Boolean(document.getElementById('db-np-name'))")
    browser.eval_js(
        "(() => { const el = document.getElementById('db-np-name'); el.value = 'UI Browser Custom Process'; el.dispatchEvent(new Event('input')); })()"
    )
    browser.click("#db-new-proc-save")
    browser.wait_for("Boolean(document.getElementById('db-btn-delete-custom'))")
    assert "UI Browser Custom Process" in browser.eval_js("document.getElementById('db-detail-pane').innerText")
    browser.click("#db-btn-delete-custom")
    browser.wait_for("!document.getElementById('db-btn-delete-custom')")
    assert not browser.exceptions


def test_system_boundary_is_movable_and_resizable_in_browser(
    live_server_url: str,
    browser: _BrowserSession,
) -> None:
    browser.goto(f"{live_server_url}/app.html?template=granular_urea_boundaries")
    browser.wait_for("window.__ECOLENS_READY__ === true")
    browser.wait_for("document.querySelectorAll('#canvas-boundaries-layer .flow-node[data-type=\"boundary\"]').length >= 2")

    # Grab an unobstructed point on the left drag strip of fg_boundary and move it
    # into open space (left & up, away from urea_synthesis and crossing SVG edges).
    before = browser.eval_js(
        """(() => {
          const el = document.querySelector('#canvas-boundaries-layer .flow-node[data-node-id="fg_boundary"]');
          const stripEl = el.querySelector('.boundary-drag-left');
          const strip = stripEl.getBoundingClientRect();
          const sx = strip.left + strip.width / 2;
          let sy = strip.top + strip.height / 2;
          let hitStrip = document.elementFromPoint(sx, sy) === stripEl;
          if (!hitStrip) {
            for (let y = strip.bottom - 6; y >= strip.top + 6; y -= 6) {
              if (document.elementFromPoint(sx, y) === stripEl) {
                sy = y;
                hitStrip = true;
                break;
              }
            }
          }
          return {
            x: parseFloat(el.style.left),
            y: parseFloat(el.style.top),
            w: parseFloat(el.style.width),
            h: parseFloat(el.style.height),
            sx,
            sy,
            hitStrip,
          };
        })()"""
    )
    assert before["hitStrip"] is True
    browser.drag(before["sx"], before["sy"], before["sx"] - 40, before["sy"] - 30)
    after_move = browser.eval_js(
        """(() => {
          const el = document.querySelector('#canvas-boundaries-layer .flow-node[data-node-id="fg_boundary"]');
          const resize = el.querySelector('.boundary-resize-handle').getBoundingClientRect();
          const badge = el.querySelector('.boundary-badge').getBoundingClientRect();
          return {
            x: parseFloat(el.style.left),
            y: parseFloat(el.style.top),
            selected: el.classList.contains('is-selected'),
            rx: resize.left + resize.width / 2,
            ry: resize.top + resize.height / 2,
            bx: badge.left + badge.width / 2,
            by: badge.top + badge.height / 2,
          };
        })()"""
    )
    assert after_move["selected"] is True
    assert after_move["x"] < before["x"]
    assert after_move["y"] < before["y"]

    # Also drag via the badge (stays above interior nodes regardless of OS font metrics)
    browser.drag(after_move["bx"], after_move["by"], after_move["bx"] + 40, after_move["by"] + 15)
    after_badge_move = browser.eval_js(
        """(() => {
          const el = document.querySelector('#canvas-boundaries-layer .flow-node[data-node-id="fg_boundary"]');
          const resize = el.querySelector('.boundary-resize-handle').getBoundingClientRect();
          return {
            x: parseFloat(el.style.left),
            y: parseFloat(el.style.top),
            rx: resize.left + resize.width / 2,
            ry: resize.top + resize.height / 2,
          };
        })()"""
    )
    assert after_badge_move["x"] > after_move["x"]
    assert after_badge_move["y"] > after_move["y"]

    # Resize fg_boundary via its bottom-right handle
    browser.drag(after_badge_move["rx"], after_badge_move["ry"], after_badge_move["rx"] + 50, after_badge_move["ry"] + 40)
    after_resize = browser.eval_js(
        """(() => {
          const el = document.querySelector('#canvas-boundaries-layer .flow-node[data-node-id="fg_boundary"]');
          return { w: parseFloat(el.style.width), h: parseFloat(el.style.height) };
        })()"""
    )
    assert after_resize["w"] > before["w"]
    assert after_resize["h"] > before["h"]

    # Newly added boundary on a blueprint is selected and movable from its interior
    browser.goto(f"{live_server_url}/app.html?blueprint=cradle_to_gate")
    browser.wait_for("window.__ECOLENS_READY__ === true")
    browser.eval_js(
        """(() => {
          const btn = Array.from(document.querySelectorAll('#library-panel .palette-item')).find(b => /boundary/i.test(b.textContent));
          if (!btn) throw new Error('System boundary button not found in library');
          btn.click();
        })()"""
    )
    browser.wait_for("document.querySelectorAll('#canvas-boundaries-layer .flow-node[data-type=\"boundary\"]').length === 1")
    new_b = browser.eval_js(
        """(() => {
          const el = document.querySelector('#canvas-boundaries-layer .flow-node[data-type="boundary"]');
          const rect = el.getBoundingClientRect();
          return {
            x: parseFloat(el.style.left),
            y: parseFloat(el.style.top),
            cx: rect.left + rect.width / 2,
            cy: rect.top + rect.height / 2,
            selected: el.classList.contains('is-selected'),
          };
        })()"""
    )
    assert new_b["selected"] is True
    browser.drag(new_b["cx"], new_b["cy"], new_b["cx"] + 80, new_b["cy"] + 60)
    moved_new_b = browser.eval_js(
        """(() => {
          const el = document.querySelector('#canvas-boundaries-layer .flow-node[data-type="boundary"]');
          return { x: parseFloat(el.style.left), y: parseFloat(el.style.top) };
        })()"""
    )
    assert moved_new_b["x"] > new_b["x"]
    assert moved_new_b["y"] > new_b["y"]
    assert not browser.exceptions


def test_lca_agent_docked_workflow_and_no_db_mode_in_browser(
    live_server_url: str,
    browser: _BrowserSession,
) -> None:
    """Landing quick launcher boots docked Agent panel in No DB mode, renders canvas, and runs edits cleanly."""
    browser.goto(live_server_url)
    browser.wait_for("document.querySelector('#landing-agent-form') !== null")

    # Submit quick-launch prompt with No DB toggle checked from landing hero bar
    browser.eval_js(
        """(() => {
          document.querySelector('#landing-agent-input').value = 'Build an LCA of a vertical mushroom farm';
          document.querySelector('#landing-agent-nodb').checked = true;
          document.querySelector('#btn-landing-agent').click();
        })()"""
    )

    browser.wait_for("window.location.pathname.endsWith('/app.html') && window.__ECOLENS_READY__ === true")
    search = browser.eval_js("window.location.search")
    assert "agent=1" in search and "data_mode=no_database" in search
    browser.wait_for("document.querySelector('#workspace-grid.show-agent #agent-plan-card') !== null")
    assert browser.eval_js("Boolean(document.querySelector('#agent-plan-card .agent-plan-meta-grid'))") is True
    assert browser.eval_js("document.querySelectorAll('#agent-plan-card .agent-stage-card').length >= 5") is True

    # Verify No Database mode is active cleanly
    assert browser.eval_js("document.querySelector('#agent-mode-no-db').classList.contains('is-active')") is True

    # Approve plan -> question appears -> fast-forward with Build structure now -> canvas + result card render
    browser.eval_js("document.querySelector('#agent-plan-approve').click()")
    browser.wait_for("document.querySelector('#agent-question-card') !== null")
    browser.eval_js("document.querySelector('#agent-skip-build').click()")

    browser.wait_for("document.querySelector('#agent-result-card') !== null")
    browser.wait_for("document.querySelectorAll('#canvas-nodes-layer .flow-node').length >= 5")

    grade_txt = browser.eval_js("document.querySelector('#agent-result-grade').textContent")
    assert "Grade" in grade_txt

    # Measurement advice is a read-only turn, not an automatic credit.
    before_nodes = browser.eval_js("document.querySelectorAll('#canvas-nodes-layer .flow-node').length")
    browser.eval_js("document.querySelector('#agent-measure-next').click()")
    browser.wait_for("document.querySelector('#agent-priorities') !== null")
    assert browser.eval_js("document.querySelectorAll('#canvas-nodes-layer .flow-node').length") == before_nodes

    # Intent Gate: New session -> "Hi" stays conversational without opening #agent-plan-card
    browser.click("#agent-reset-btn")
    browser.wait_for("document.querySelector('#agent-prompt-input') !== null")
    browser.eval_js(
        """(() => {
          document.querySelector('#agent-prompt-input').value = 'Hi';
          document.querySelector('#agent-composer-form').dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
        })()"""
    )
    browser.wait_for(
        "document.querySelectorAll('.agent-msg').length >= 2 "
        "&& !document.querySelector('#agent-start-btn').disabled"
    )
    assert browser.eval_js("document.querySelector('#agent-plan-card') === null") is True

    # Imaginary prompt -> rejected cleanly without building a fake plan
    browser.eval_js(
        """(() => {
          document.querySelector('#agent-prompt-input').value = 'Build an LCA of 1 kg unicorn tears';
          document.querySelector('#agent-composer-form').dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
        })()"""
    )
    browser.wait_for("document.body.innerText.includes('unicorn') && document.querySelector('#agent-plan-card') === null")

    assert not browser.exceptions


def test_why_ecolens_comparison_page_in_browser(
    live_server_url: str,
    browser: _BrowserSession,
) -> None:
    """React comparison page renders styled matrix, imagery, filtering, and theme toggle without errors."""
    browser.goto(f"{live_server_url}/why-ecolens.html")
    browser.wait_for("document.querySelectorAll('#comparison-matrix tbody tr').length === 7")

    # Verify Tailwind/Canopy CSS actually loaded (Canopy Night #080b09 -> rgb(8, 11, 9))
    assert browser.eval_js("getComputedStyle(document.body).backgroundColor") == "rgb(8, 11, 9)"

    # Verify both Canopy imagery assets load with non-zero dimensions
    browser.wait_for("Array.from(document.querySelectorAll('main img')).every(i => i.complete && i.naturalWidth > 0)")

    # Filter matrix to Transparency & QA rows
    browser.eval_js(
        "Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('Transparency & QA')).click()"
    )
    browser.wait_for("document.querySelectorAll('#comparison-matrix tbody tr').length === 3")

    # Toggle Botanical Stone light theme and back
    browser.eval_js(
        "Array.from(document.querySelectorAll('header button')).find(b => b.textContent.trim() === 'Light').click()"
    )
    assert browser.eval_js("document.documentElement.getAttribute('data-theme')") == "light"

    assert not browser.exceptions


def test_public_supporting_pages_in_browser(
    live_server_url: str,
    browser: _BrowserSession,
) -> None:
    """All Phase 3 public routes mount React bundles, hydrate live endpoints, and preserve zero horizontal overflow."""
    routes_checks = [
        ("/product/", "document.querySelector('#canvas') !== null"),
        ("/how-it-works/", "document.body.textContent.includes('Step 01')"),
        ("/use-cases/", "document.body.textContent.includes('Illustrative Scenario')"),
        ("/structures/", "document.body.textContent.includes('Cradle-to-Gate')"),
        ("/examples/", "document.body.textContent.includes('Urea')"),
        ("/methodology/", "document.body.textContent.includes('Leontief')"),
        ("/learn/", "document.body.textContent.includes('Functional Unit')"),
        ("/desktop/", "document.querySelector('#btn-download-dmg') !== null"),
    ]
    for path, ready_js in routes_checks:
        browser.goto(f"{live_server_url}{path}")
        browser.wait_for(ready_js)
        overflow = browser.eval_js("document.documentElement.scrollWidth - window.innerWidth")
        assert overflow <= 0, f"Horizontal overflow on {path}: {overflow}"

    assert not browser.exceptions



