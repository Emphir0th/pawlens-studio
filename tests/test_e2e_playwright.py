from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser, ConsoleMessage, Page, Response, sync_playwright


def _find_chrome_executable() -> Path | None:
    configured = os.getenv("PAWLENS_CHROME_BIN", "").strip()
    if configured and Path(configured).exists():
        return Path(configured)
    candidates = [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    ]
    for path in candidates:
        if path.exists():
            return path
    for cmd in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        found = shutil.which(cmd)
        if found:
            return Path(found)
    return None


def _canvas_has_ink(page: Page, selector: str) -> bool:
    return bool(
        page.evaluate(
            """(sel) => {
                const c = document.querySelector(sel);
                if (!c || c.width === 0 || c.height === 0) return false;
                const ctx = c.getContext('2d');
                if (!ctx) return false;
                const data = ctx.getImageData(0, 0, c.width, c.height).data;
                let nonZeroAlpha = 0;
                for (let i = 3; i < data.length; i += 16) {
                    if (data[i] > 0) nonZeroAlpha++;
                }
                return nonZeroAlpha > 20;
            }""",
            selector,
        )
    )


def _canvas_has_variance(page: Page, selector: str) -> bool:
    return bool(
        page.evaluate(
            """(sel) => {
                const c = document.querySelector(sel);
                if (!c || c.width === 0 || c.height === 0) return false;
                const ctx = c.getContext('2d');
                if (!ctx) return false;
                const data = ctx.getImageData(0, 0, c.width, c.height).data;
                const firstR = data[0], firstG = data[1], firstB = data[2];
                let diffCount = 0;
                for (let i = 0; i < data.length; i += 32) {
                    if (
                        Math.abs(data[i] - firstR) > 12 ||
                        Math.abs(data[i + 1] - firstG) > 12 ||
                        Math.abs(data[i + 2] - firstB) > 12
                    ) {
                        diffCount++;
                    }
                }
                return diffCount > 40;
            }""",
            selector,
        )
    )


@pytest.fixture(scope="module")
def browser() -> Any:
    chrome_exe = _find_chrome_executable()
    with sync_playwright() as pw:
        launch_kwargs: dict[str, Any] = {
            "headless": True,
            "args": ["--no-sandbox", "--disable-dev-shm-usage"],
        }
        if chrome_exe is not None:
            launch_kwargs["executable_path"] = str(chrome_exe)
        try:
            br: Browser = pw.chromium.launch(**launch_kwargs)
        except Exception as exc:
            pytest.skip(f"Chromium/Chrome not available for Playwright E2E tests: {exc}")
        yield br
        br.close()


def _open_monitored_page(browser: Browser, url: str) -> tuple[Page, list[str], list[str], list[tuple[int, str]]]:
    context = browser.new_context(viewport={"width": 1366, "height": 900}, accept_downloads=True)
    page = context.new_page()
    console_errors: list[str] = []
    page_errors: list[str] = []
    server_500s: list[tuple[int, str]] = []
    allow_expected_400 = False

    def on_console(msg: ConsoleMessage) -> None:
        if msg.type == "error":
            text = msg.text or ""
            if allow_expected_400 and "400" in text and "Failed to load resource" in text:
                return
            console_errors.append(text)

    def on_pageerror(err: Exception) -> None:
        page_errors.append(str(err))

    def on_response(resp: Response) -> None:
        if resp.status >= 500:
            server_500s.append((resp.status, resp.url))

    page.on("console", on_console)
    page.on("pageerror", on_pageerror)
    page.on("response", on_response)
    page._set_allow_expected_400 = lambda flag: _set_flag(flag)  # type: ignore[attr-defined]

    def _set_flag(flag: bool) -> None:
        nonlocal allow_expected_400
        allow_expected_400 = flag

    page.goto(url, wait_until="networkidle")
    return page, console_errors, page_errors, server_500s


def test_e2e_landing_theme_lang_and_samples(browser: Browser, live_server_url: str) -> None:
    page, console_errors, page_errors, server_500s = _open_monitored_page(browser, live_server_url)
    try:
        page.wait_for_selector("#sample-gallery .sample-card", timeout=10000)
        assert page.locator("#sample-gallery .sample-card").count() >= 8
        pill_text = page.locator("#ai-status-pill").inner_text()
        assert pill_text.strip() != ""

        # Pro <-> Cute look toggle
        assert not page.evaluate("document.body.classList.contains('cute')")
        page.click("#btn-look")
        assert page.evaluate("document.body.classList.contains('cute')")
        page.click("#btn-look")
        assert not page.evaluate("document.body.classList.contains('cute')")

        # Dark <-> Light theme toggle
        assert not page.evaluate("document.body.classList.contains('light')")
        page.click("#btn-theme")
        assert page.evaluate("document.body.classList.contains('light')")
        page.click("#btn-theme")
        assert not page.evaluate("document.body.classList.contains('light')")

        # CN / EN / Bi language switcher + no horizontal overflow
        for lang_code in ("zh", "en", "bi"):
            page.click(f'.lang-btn[data-lang="{lang_code}"]')
            assert page.evaluate(f"document.querySelector('.lang-btn[data-lang=\"{lang_code}\"]').classList.contains('active')")
            overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert overflow <= 2, f"Horizontal overflow detected in lang={lang_code}: {overflow}px"

        assert console_errors == []
        assert page_errors == []
        assert server_500s == []
    finally:
        page.context.close()


def test_e2e_photo_workflows_overlay_instruments_save_export(
    browser: Browser, live_server_url: str, fixtures_dir: Path
) -> None:
    page, console_errors, page_errors, server_500s = _open_monitored_page(browser, live_server_url)
    try:
        # 1. Upload cat_curious.jpg
        with page.expect_response(lambda r: "/api/analyze/media" in r.url, timeout=35000):
            page.set_input_files("#global-file-input", str(fixtures_dir / "cat_curious.jpg"))
        page.wait_for_selector("#workspace-expression:not([hidden])", timeout=10000)
        page.wait_for_function("() => document.getElementById('mood-title').textContent.trim() !== '—'")
        page.wait_for_timeout(350)

        assert _canvas_has_ink(page, "#overlay-canvas")
        assert page.locator("#mood-title").inner_text().strip() not in ("", "—")
        assert page.locator("#expr-meaning").inner_text().strip() not in ("", "—")
        assert page.locator("#expr-reply").inner_text().strip() not in ("", "—")
        assert page.locator("#voice-quote").inner_text().strip() not in ("", "—")

        # Labels toggle
        assert not page.locator("#speech-bubble").is_hidden()
        page.click("#toggle-labels")
        assert page.locator("#speech-bubble").is_hidden()
        page.click("#toggle-labels")
        assert not page.locator("#speech-bubble").is_hidden()

        # Species correction override (dog -> cat), then reset via #btn-new-file on new upload
        with page.expect_response(lambda r: "/api/analyze/media" in r.url, timeout=35000):
            page.select_option("#species-select", "dog")
        page.wait_for_function("() => document.getElementById('species-badge').textContent.includes('Dog')")
        with page.expect_response(lambda r: "/api/analyze/media" in r.url, timeout=35000):
            page.select_option("#species-select", "cat")
        page.wait_for_function("() => document.getElementById('species-badge').textContent.includes('Cat')")

        # Context modal / override
        page.select_option("#context-select", "feeding")
        with page.expect_response(lambda r: "/api/interpret/context" in r.url, timeout=10000):
            page.click("#btn-apply-context")
        page.wait_for_selector("#toast.visible", timeout=5000)

        # Eye/Ear zoom dialog
        page.click("#crop-eye-l")
        page.wait_for_selector("#modal-crop[open]", timeout=5000)
        page.click("#modal-crop .modal-close")
        assert page.locator("#modal-crop[open]").count() == 0

        # Voiceover button click works cleanly with zero console errors
        page.click("#btn-voiceover")
        page.wait_for_timeout(200)
        page.click("#btn-voiceover")

        # Export JSON & Markdown reports
        with page.expect_download() as dl_json:
            page.click("#btn-export-json")
        assert dl_json.value.suggested_filename.endswith(".json")

        with page.expect_download() as dl_md:
            page.click("#btn-export-md")
        assert dl_md.value.suggested_filename.endswith(".md")

        # Save to IndexedDB & verify Saved tab
        page.click("#btn-save")
        page.wait_for_timeout(300)
        page.click('.nav-tab[data-tab="saved"]')
        page.wait_for_selector("#saved-grid .saved-card", timeout=5000)
        assert page.locator("#saved-grid .saved-card").count() >= 1

        # 2. Return to Expression, click #btn-new-file while species was 'cat', then upload dog_attentive.jpg
        page.click('.nav-tab[data-tab="expression"]')
        page.click("#btn-new-file")
        assert page.locator("#species-select").input_value() == "auto"
        with page.expect_response(lambda r: "/api/analyze/media" in r.url, timeout=35000):
            page.set_input_files("#global-file-input", str(fixtures_dir / "dog_attentive.jpg"))
        assert page.locator("#species-select").input_value() == "auto"
        page.wait_for_function("() => document.getElementById('species-badge').textContent.includes('Dog')", timeout=10000)
        page.wait_for_timeout(350)
        assert _canvas_has_ink(page, "#overlay-canvas")
        assert page.locator("#mood-title").inner_text().strip() not in ("", "—")

        assert console_errors == []
        assert page_errors == []
        assert server_500s == []
    finally:
        page.context.close()


def test_e2e_mobile_390x844_zero_horizontal_overflow(
    browser: Browser, live_server_url: str, fixtures_dir: Path
) -> None:
    page, console_errors, page_errors, server_500s = _open_monitored_page(browser, live_server_url)
    try:
        page.set_viewport_size({"width": 390, "height": 844})

        # Expression workspace overflow check after uploading cat_curious.jpg
        with page.expect_response(lambda r: "/api/analyze/media" in r.url, timeout=35000):
            page.set_input_files("#global-file-input", str(fixtures_dir / "cat_curious.jpg"))
        page.wait_for_selector("#workspace-expression:not([hidden])", timeout=10000)
        page.wait_for_timeout(300)
        expr_overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        assert expr_overflow <= 0, f"Mobile horizontal overflow in #workspace-expression: {expr_overflow}px"

        # Cat Audio workspace overflow check after uploading meow_solicitation.wav
        page.click('.nav-tab[data-tab="audio"]')
        with page.expect_response(lambda r: "/api/analyze/audio" in r.url, timeout=35000):
            page.set_input_files("#audio-file-input", str(fixtures_dir / "meow_solicitation.wav"))
        page.wait_for_selector("#audio-results-stage:not([hidden])", timeout=10000)
        page.wait_for_timeout(250)
        audio_overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        assert audio_overflow <= 0, f"Mobile horizontal overflow in #workspace-audio: {audio_overflow}px"

        assert console_errors == []
        assert page_errors == []
        assert server_500s == []
    finally:
        page.context.close()


def test_e2e_video_with_audio_jump_and_cat_audio_studio(
    browser: Browser, live_server_url: str, fixtures_dir: Path
) -> None:
    page, console_errors, page_errors, server_500s = _open_monitored_page(browser, live_server_url)
    try:
        # Flow (c): Upload cat_with_meow.mp4 in Expression workspace
        with page.expect_response(lambda r: "/api/analyze/media" in r.url, timeout=35000):
            page.set_input_files("#global-file-input", str(fixtures_dir / "cat_with_meow.mp4"))
        page.wait_for_selector("#timeline:not([hidden])", timeout=10000)
        page.wait_for_selector("#timeline-keyframes .kf-chip", timeout=5000)
        page.wait_for_selector("#timeline-events .seg-chip", timeout=5000)
        page.wait_for_selector("#embedded-audio-card #btn-jump-cat-audio", timeout=5000)

        # 1-click jump from embedded summary card into Cat Audio studio
        page.click("#btn-jump-cat-audio")
        page.wait_for_selector("#workspace-audio:not([hidden])", timeout=5000)
        page.wait_for_selector("#audio-results-stage:not([hidden])", timeout=5000)
        page.wait_for_timeout(250)
        assert _canvas_has_variance(page, "#audio-viz-canvas")

        # Flow (d): Upload standalone meow_solicitation.wav & cat_with_meow.mp4 directly in Cat Audio tab
        with page.expect_response(lambda r: "/api/analyze/audio" in r.url, timeout=35000):
            page.set_input_files("#audio-file-input", str(fixtures_dir / "meow_solicitation.wav"))
        page.wait_for_function(
            "() => document.getElementById('audio-source-badge').textContent.includes('Audio')",
            timeout=10000,
        )
        page.wait_for_timeout(200)
        assert page.locator("#audio-class-badge").inner_text().strip() not in ("", "—")
        assert page.locator("#audio-mood-intent").inner_text().strip() not in ("", "—")
        assert page.locator("#audio-reply").inner_text().strip() not in ("", "—")
        assert page.locator("#audio-telemetry .tel-card").count() >= 6
        assert page.locator("#audio-cues .audio-cue-row").count() >= 3
        assert _canvas_has_variance(page, "#audio-viz-canvas")

        with page.expect_response(lambda r: "/api/analyze/audio" in r.url, timeout=35000):
            page.set_input_files("#audio-file-input", str(fixtures_dir / "cat_with_meow.mp4"))
        page.wait_for_function(
            "() => document.getElementById('audio-source-badge').textContent.includes('Video')",
            timeout=10000,
        )
        page.wait_for_timeout(200)
        assert _canvas_has_variance(page, "#audio-viz-canvas")

        # Flow (e): Upload silence.wav -> clear warning banner, zero errors
        with page.expect_response(lambda r: "/api/analyze/audio" in r.url, timeout=35000):
            page.set_input_files("#audio-file-input", str(fixtures_dir / "silence.wav"))
        page.wait_for_selector("#audio-alert:not([hidden])", timeout=10000)
        alert_text = page.locator("#audio-alert").inner_text().strip()
        assert len(alert_text) > 10

        # Upload corrupt.mp3 -> HTTP 400 JSON handled cleanly into #audio-alert, zero unhandled errors
        page._set_allow_expected_400(True)  # type: ignore[attr-defined]
        with page.expect_response(lambda r: "/api/analyze/audio" in r.url, timeout=35000):
            page.set_input_files("#audio-file-input", str(fixtures_dir / "corrupt.mp3"))
        page.wait_for_function(
            "() => !document.getElementById('audio-alert').hidden && /CORRUPT_/i.test(document.getElementById('audio-alert').textContent || '')",
            timeout=10000,
        )
        page._set_allow_expected_400(False)  # type: ignore[attr-defined]

        assert console_errors == []
        assert page_errors == []
        assert server_500s == []
    finally:
        page.context.close()
