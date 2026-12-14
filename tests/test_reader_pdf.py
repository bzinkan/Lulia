"""Original page numbers, limits and safe failures for teacher-picked files."""
import fitz
import pytest

from src.lms_agents.tools import reader_pdf
from tests.test_reader_sources import lab


def document(password=False):
    with fitz.open() as doc:
        for i in range(1, 7):
            page = doc.new_page()
            if i != 4:
                page.insert_text((40, 40), f"Excerpt from page {i}")
        return doc.tobytes(**({"encryption": fitz.PDF_ENCRYPT_AES_256, "user_pw": "locked"} if password else {}))


def test_choose_discontinuous_pages_without_renumbering():
    preview = reader_pdf.extract(document(), "2,4-5")
    assert preview["page_count"] == 6
    assert [b["id"] for b in preview["blocks"]] == [2, 4, 5]
    assert preview["blocks"][0]["text"] == "Excerpt from page 2"
    assert preview["blocks"][1]["unreadable"]
    assert not preview["blocks"][2]["truncated"]


@pytest.mark.parametrize("bad", ["2,2", "2,-1", "999", "1-345678", "0", "3-1", "2,,,3", "2-3,3"])
def test_bad_selection(bad):
    with pytest.raises(reader_pdf.PdfProblem):
        reader_pdf.extract(document(), bad)


def test_unusable_files():
    for data in (b"not a PDF", document(True), b"%PDF-broken", b"%PDF-" + b"x" * reader_pdf.MAX_BYTES):
        with pytest.raises(reader_pdf.PdfProblem):
            reader_pdf.extract(data, "")


def test_preview_http_access_and_selected_pages(lab, monkeypatch):
    def preview(*, tid=lab.teacher, name="chosen.pdf", data=None):
        return lab.client.post("/create/reader/pdf",
                               files={"file": (name, document() if data is None else data, "application/pdf")},
                               data={"class_id": lab.classroom, "pages": "2,5"}, headers=lab.headers(tid))

    assert preview(tid=lab.other).status_code == 404
    assert preview(name="file.docx").status_code == 422
    assert preview(data=b"no").status_code == 422
    response = preview()
    assert response.status_code == 200, response.text
    assert response.headers.get("cache-control") == "no-store"
    pages = response.json()["blocks"]
    assert [b["id"] for b in pages] == [2, 5]
    lab.send.assert_not_called()
    for action in ("worksheet", "study_guide", "quiz_test", "slide_deck"):
        result = lab.post({"kind": "pdf", "title": "Habitats", "action": action,
                           "blocks": [{"id": b["id"], "text": b["text"]} for b in pages]})
        assert result.status_code == 200, result.text
        wo = lab.send.call_args.args[0].data["work_order"]
        assert wo["output_template_id"] == action
        assert [b["id"] for b in wo["reader_source"]["blocks"]] == [2, 5]
    monkeypatch.setenv("LULIA_READER_SOURCES", "off")
    assert preview().status_code == 403
