"""Reusing reviewed graphics must not cache a failure, changed variant or another class's work."""
import pytest

from src.lms_agents.tools import visual_images as images


def test_picture_reuse_is_bounded_to_one_export_and_exact_layout(monkeypatch):
    calls = []

    def capture(doc, parts, *args):
        calls.append(doc)
        return [images.Picture(b"png", 1, 1) if part else None for part in parts]

    monkeypatch.setattr(images, "_capture", capture)
    with pytest.raises(ValueError), images.reuse_drawings():
        a = images.draw(["chart"])
        a.clear()
        assert images.draw(["chart"])[0].png == b"png"
        assert len(calls) == 1
        for opt in ({"css": ".ink{}"}, {"width_px": 560}, {"body_class": "sheet"},
                    {"measure_baseline": True}, {"transparent": True}):
            images.draw(["chart"], **opt)
        images.draw(["chart", ""])
        images.draw(["chart", ""])
        images.draw(["chart B"])
        assert len(calls) == 9
        raise ValueError("stale version")
    with images.reuse_drawings():
        images.draw(["chart"])
    images.draw(["chart"])
    images.draw(["chart"])
    assert len(calls) == 12
