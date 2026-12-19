"""Exercise the real mask conversion, in-memory rendering and review gates with fake providers."""
import base64
from types import SimpleNamespace

from PIL import Image
import pytest

from src.lms_agents.tools import library_art as art, image_captioner, model_roles


def _fake(monkeypatch, verdict="PASS"):
    events = []

    def messages(**kwargs):
        events.append(kwargs["model"])
        text = "A blue circle" if kwargs["model"] == model_roles.ADVANCED else verdict
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)])

    def picture(**kwargs):
        events.append(kwargs["model"])
        assert kwargs["n"] == 1 and "A blue circle" in kwargs["prompt"]
        if "mask" in kwargs:
            mask = art._decode(kwargs["mask"][1])
            assert mask.getpixel((17, 17))[3] == 0 and mask.getpixel((0, 0))[3] == 255
        output = art._png(Image.new("RGB", (48, 48), "blue"))
        return SimpleNamespace(data=[SimpleNamespace(b64_json=base64.b64encode(output))])

    images = SimpleNamespace(edit=picture, generate=picture)
    monkeypatch.setattr(art.claude_client, "get_client", lambda **k: SimpleNamespace(messages=SimpleNamespace(create=messages)))
    monkeypatch.setattr(art.image_usage, "get_image_client", lambda **k: SimpleNamespace(images=images))
    monkeypatch.setattr(art.image_usage, "record", lambda *a, **k: None)
    monkeypatch.setattr(art, "_reserve", lambda owner, prompt: prompt)
    return events


def test_edit_preserves_every_pixel_outside_the_brush(monkeypatch):
    events = _fake(monkeypatch)
    source = Image.new("RGB", (32, 32), "white")
    mask = Image.new("L", (32, 32), 0)
    mask.paste(255, (7, 4, 26, 29))
    data = art.create("owner", "Color the circle blue", source=art._png(source), mask=art._png(mask))
    assert events == [model_roles.ADVANCED, model_roles.IMAGE, model_roles.COMPLEX]
    saved = art._decode(data)
    for y in range(32):
        for x in range(32):
            expected = (0, 0, 255, 255) if mask.getpixel((x, y)) else (255, 255, 255, 255)
            assert saved.getpixel((x, y)) == expected


def test_invalid_or_empty_selection_does_not_spend(monkeypatch):
    events = _fake(monkeypatch)
    source = art._png(Image.new("RGB", (32, 32), "white"))
    for mask in [b"invalid", art._png(Image.new("L", (7, 6), 255)), art._png(Image.new("L", (32, 32), 0))]:
        with pytest.raises(ValueError):
            art.create("owner", "Edit", source=source, mask=mask)
    assert not events


def test_no_calls_on_limit_or_returned_bytes_after_rejection(monkeypatch):
    events = _fake(monkeypatch, "FAIL")
    with pytest.raises(art.ReviewFailed):
        art.create("owner", "A circle")
    assert events == [model_roles.ADVANCED, model_roles.IMAGE, model_roles.COMPLEX]
    events.clear()
    def limit(*args):
        raise art.LimitReached
    monkeypatch.setattr(art, "_reserve", limit)
    with pytest.raises(art.LimitReached):
        art.create("owner", "A circle")
    assert not events


def test_search_caption_is_visual_planning_only(monkeypatch):
    events = _fake(monkeypatch)
    seen = []
    def reply(**kwargs):
        seen.append(kwargs["model"])
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(
            type="text", text='{"description":"A blue circle.","tags":["Circle","circle","Shape"]}')])
    monkeypatch.setattr(art.claude_client, "get_client", lambda: SimpleNamespace(messages=SimpleNamespace(create=reply)))
    assert image_captioner.caption_image(art._png(Image.new("RGB", (40, 40), "white")))["tags"] == ["circle", "shape"]
    assert seen == [model_roles.ADVANCED] and not events
