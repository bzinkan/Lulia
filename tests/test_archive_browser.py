"""Private slide batches reuse only their browser, never pages, session data or failures."""
from threading import get_ident

import pytest

from src.lms_agents.tools import visual_images as images


def test_one_lazy_browser_per_export_and_clean_page_per_uncached_batch(monkeypatch):
    from playwright.sync_api import Browser, BrowserType, sync_playwright

    calls = []
    contexts = []
    main = get_ident()
    launch, create = BrowserType.launch, Browser.new_context

    def start(engine, *args, **kwargs):
        assert main != get_ident()
        browser = launch(engine, *args, **kwargs)
        calls.append(browser)
        return browser

    def fresh(browser, **kwargs):
        assert kwargs["offline"] and kwargs["service_workers"] == "block"
        assert kwargs["java_script_enabled"] is False
        assert not browser.contexts
        context = create(browser, **kwargs)
        contexts.append(context)
        return context

    monkeypatch.setattr(BrowserType, "launch", start)
    monkeypatch.setattr(Browser, "new_context", fresh)
    with images.reuse_drawings():
        assert images.draw([""]) == [None]
    assert not calls
    with pytest.raises(ValueError, match="stale"), images.reuse_drawings():
        first = images.draw(["Left"])[0]
        assert first and not calls[0].contexts
        # Another renderer can start sync Playwright between slide batches.
        with sync_playwright():
            pass
        assert images.draw(["Left"])[0] == first
        assert images.draw(["Right"])[0] != first
        assert images.draw(['<img src="data:image/png;base64,AA==">']) == [None]
        assert images.draw(['<img src="data:image/png;base64,AA==">']) == [None]
        assert len(calls) == 1 and len(contexts) == 4 and not calls[0].contexts
        raise ValueError("stale")
    assert not calls[0].is_connected() and images._archive_drawings.get() is None
    with images.reuse_drawings():
        assert images.draw(["Left"])[0] == first
    assert len(calls) == 2 and len(contexts) == 5 and not calls[1].is_connected()
