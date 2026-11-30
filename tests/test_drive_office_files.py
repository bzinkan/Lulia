"""Word and Excel planning files chosen from Google Drive are read like a Google Doc and
a Google Sheet (Phase 120). Every file here is made in the test."""
import asyncio
import csv
import io
import zipfile
from datetime import date, datetime

import httpx
import pytest

from src.lms_agents.tools import calendar_grid, office_reader
from src.lms_agents.tools import google_integration_sync as sync

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def _docx(build) -> bytes:
    from docx import Document
    document, out = Document(), io.BytesIO()
    build(document)
    document.save(out)
    return out.getvalue()


def _xlsx(build) -> bytes:
    from openpyxl import Workbook
    book, out = Workbook(), io.BytesIO()
    build(book)
    book.save(out)
    return out.getvalue()


def _add_xml(document, xml: str):
    """Put raw Word XML at the end of the body, for what python-docx cannot write."""
    from docx.oxml import parse_xml
    root = parse_xml(f'<w:root xmlns:w="{W}" xmlns:m="{M}">{xml}</w:root>')
    for child in list(root):
        document.element.body.insert(len(document.element.body) - 1, child)


def _fill(table, rows):
    for row, values in zip(table.rows, rows):
        for cell, value in zip(row.cells, values):
            cell.text = value


def _lesson_plan(document):
    document.add_heading("Unit 3 plans", 0)
    document.add_heading("Lesson 1: Water cycle", 1)
    document.add_paragraph("Students observe evaporation on 2026-11-24 (5.NF.1).")
    document.add_paragraph("cups and ice", style="List Bullet")
    document.add_paragraph("Lesson 2: Rainfall")   # no heading style, as many teachers write it


def _pacing_book(book):
    sheet = book.active
    sheet.append(["6th Grade Pacing"])
    sheet.append([])
    sheet.append(["Module", "Lesson", "Days", "Standards", "Date"])
    sheet.append(["Module 3: Ratios", "Ratio language", 2, "6.RP.1", datetime(2026, 11, 30)])
    sheet.append([None, "Unit rates", 1.0, "6.RP.2, 6.RP.3", datetime(2026, 12, 2)])
    sheet.append([None, "Module 3 test", 1, None, datetime(2026, 12, 3)])
    book.create_sheet("Other tab").append(["Module", "Lesson"])


# ---------------------------------------------------------------- Word


def test_a_word_plan_gives_the_text_a_google_doc_gives():
    text = office_reader.word_markdown(_docx(_lesson_plan))
    assert text.split("\n\n") == [
        "# Unit 3 plans", "# Lesson 1: Water cycle", "Students observe evaporation on 2026-11-24 (5.NF.1).",
        "* cups and ice", "Lesson 2: Rainfall",
    ]
    signals = sync.drive_signals(text)
    assert [lesson["title"] for lesson in signals["lessons"]] == [
        "Unit 3 plans", "Lesson 1: Water cycle", "Lesson 2: Rainfall"]
    assert signals["dates"] == ["2026-11-24"] and signals["standards"] == ["5.NF.1"]
    # The same passages reach the class's knowledge base, under the same headings.
    assert [section["heading"] for section in sync._sections(text)] == ["Lesson 1: Water cycle"]


def test_headings_come_from_any_style_based_on_one_and_text_is_never_taken_for_a_heading():
    def build(document):
        from docx.enum.style import WD_STYLE_TYPE
        document.styles.add_style("District Heading", WD_STYLE_TYPE.PARAGRAPH).base_style = document.styles["Heading 2"]
        document.add_paragraph("Week 4", style="District Heading")
        document.add_paragraph("# of days: 5")
        document.add_paragraph("| not a table |")
        document.add_paragraph("   ")
        document.add_paragraph("line one\nline two")
        document.styles.add_style("toc 1", WD_STYLE_TYPE.PARAGRAPH)
        document.add_paragraph("Lesson 9: Only in the contents\t3", style="toc 1")
        _add_xml(document, '<w:p><w:pPr><w:outlineLvl w:val="2"/></w:pPr><w:r><w:t>Outline heading</w:t></w:r></w:p>')

    assert office_reader.word_markdown(_docx(build)).split("\n\n") == [
        "## Week 4", "\\# of days: 5", "\\| not a table |", "line one\nline two", "### Outline heading"]


def test_words_inside_content_controls_links_and_tracked_changes_are_read_once():
    def build(document):
        _add_xml(document, """
            <w:sdt><w:sdtPr/><w:sdtContent>
              <w:p><w:r><w:t>Topic: </w:t></w:r><w:sdt><w:sdtPr/><w:sdtContent><w:r><w:t>Decimals</w:t></w:r></w:sdtContent></w:sdt></w:p>
            </w:sdtContent></w:sdt>
            <w:sdt><w:sdtPr><w:showingPlcHdr/></w:sdtPr><w:sdtContent>
              <w:p><w:r><w:t>Click or tap here to enter text.</w:t></w:r></w:p></w:sdtContent></w:sdt>
            <w:p><w:r><w:t xml:space="preserve">Read </w:t></w:r><w:del><w:r><w:delText>page 3</w:delText></w:r></w:del>
              <w:ins><w:r><w:t>page 4</w:t></w:r></w:ins><w:hyperlink><w:r><w:t xml:space="preserve"> in the book</w:t></w:r></w:hyperlink></w:p>
            <w:p><w:r><w:t xml:space="preserve">Add </w:t></w:r><m:oMath><m:f><m:num><m:r><m:t>1</m:t></m:r></m:num>
              <m:den><m:r><m:t>2</m:t></m:r></m:den></m:f><m:r><m:t>+</m:t></m:r><m:sSup><m:e><m:r><m:t>3</m:t></m:r></m:e>
              <m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup></m:oMath></w:p>""")

    assert office_reader.word_markdown(_docx(build)).split("\n\n") == [
        "Topic: Decimals", "Read page 4 in the book", "Add 1/2+3^2"]


def test_a_pacing_table_in_a_word_file_becomes_pacing():
    def build(document):
        header = document.add_table(rows=1, cols=5)   # a school's own box above the pacing
        _fill(header, [["Teacher", "Grade", "Room", "Year", "Subject"]])
        document.add_paragraph("")
        table = document.add_table(rows=5, cols=4)
        _fill(table, [["6th grade math", "", "", ""], ["Module", "Lesson", "Days", "Standards"],
                      ["Module 3: Ratios", "Ratio language | tables", "2", "6.RP.1"], ["", "Unit rates", "1", "6.RP.2"],
                      ["", "Percents", "3", "6.RP.3"]])
        table.cell(0, 0).merge(table.cell(0, 3))
        table.cell(2, 0).merge(table.cell(4, 0))

    text = office_reader.word_markdown(_docx(build))
    assert len(calendar_grid.markdown_tables(text)) == 2
    pacing = sync.drive_signals(text)["pacing"]
    assert pacing["errors"] == [] and [unit["name"] for unit in pacing["units"]] == ["Module 3: Ratios"]
    lessons = pacing["units"][0]["lessons"]
    assert [lesson["title"] for lesson in lessons] == ["Ratio language | tables", "Unit rates", "Percents"]
    assert [lesson["periods"] for lesson in lessons] == [2, 1, 3]
    assert lessons[2]["target_standards"] == ["6.RP.3"]


def test_table_cells_that_are_form_fields_keep_their_columns():
    cell = "<w:tc><w:p><w:r><w:t>{}</w:t></w:r></w:p></w:tc>"
    control = "<w:sdt><w:sdtPr>{}</w:sdtPr><w:sdtContent>{}</w:sdtContent></w:sdt>"

    def row(*cells):
        return f"<w:tr>{''.join(cells)}</w:tr>"

    def build(document):
        _add_xml(document, "<w:tbl>" + row(cell.format("Unit"), cell.format("Lesson"), cell.format("Objective"), cell.format("Days"))
                 + row(cell.format("Unit 1"), control.format("", cell.format("Place value")),
                       control.format("<w:showingPlcHdr/>", cell.format("Click to enter text")), cell.format("4"))
                 + "</w:tbl>")

    lesson = sync.drive_signals(office_reader.word_markdown(_docx(build)))["pacing"]["units"][0]["lessons"][0]
    assert (lesson["title"], lesson["objective"], lesson["periods"]) == ("Place value", "Place value", 4)


def test_a_month_grid_in_word_is_a_planner_and_a_merged_box_is_each_of_its_days():
    def build(document):
        for month, first, weeks in (("November 2026", 1, 5), ("December 2026", 1, 5)):
            table = document.add_table(rows=2 + 2 * weeks, cols=7)
            table.cell(0, 0).text = month
            table.cell(0, 0).merge(table.cell(0, 6))
            _fill(table, [[""] * 7, ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]])
            table.cell(0, 0).text = month
            start = date(2026, 11, 1) if month.startswith("Nov") else date(2026, 11, 29)
            for week in range(weeks):
                for column in range(7):
                    day = date.fromordinal(start.toordinal() + week * 7 + column)
                    table.cell(2 + 2 * week, column).text = str(day.day)
                    if 0 < column < 6:
                        table.cell(3 + 2 * week, column).text = f"Mod 4 L{week + 1}"
            if month.startswith("Dec"):
                for column in range(2, 6):   # Tuesday to Friday of the week of December 20
                    table.cell(9, column).text = ""
                table.cell(9, 1).text = "Winter Break"
                table.cell(9, 1).merge(table.cell(9, 5))

    planner = calendar_grid.read_planner(office_reader.word_markdown(_docx(build)))
    assert [row["date"] for row in planner["days_off"] if row["label"] == "Winter Break"] == [
        "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25"]
    assert planner["pacing"]["units"][0]["name"] == "Module 4"


# ---------------------------------------------------------------- Excel


def test_an_excel_pacing_sheet_reads_like_a_google_sheet():
    text = office_reader.excel_csv(_xlsx(_pacing_book))
    assert list(csv.reader(io.StringIO(text))) == [
        ["6th Grade Pacing", "", "", "", ""], ["", "", "", "", ""], ["Module", "Lesson", "Days", "Standards", "Date"],
        ["Module 3: Ratios", "Ratio language", "2", "6.RP.1", "2026-11-30"],
        ["", "Unit rates", "1", "6.RP.2, 6.RP.3", "2026-12-02"], ["", "Module 3 test", "1", "", "2026-12-03"],
    ]
    pacing = sync.drive_signals(text, is_csv=True)["pacing"]
    assert pacing["errors"] == []
    lessons = pacing["units"][0]["lessons"]
    assert [(lesson["title"], lesson["periods"], lesson["planned_date"]) for lesson in lessons] == [
        ("Ratio language", 2, "2026-11-30"), ("Unit rates", 1, "2026-12-02"), ("Module 3 test", 1, "2026-12-03")]
    assert lessons[1]["target_standards"] == ["6.RP.2", "6.RP.3"] and lessons[2]["kind"] == "assessment"


@pytest.mark.parametrize("value, number_format, expected", [
    (datetime(2026, 11, 30), "mm-dd-yy", "2026-11-30"),
    (datetime(2026, 11, 30), '[$-409]mmmm\\ d\\,\\ yyyy;@', "2026-11-30"),
    # Excel gives 1/11 the year it was typed in. The sheet does not show it, so it is not read.
    (datetime(2026, 1, 11), "d-mmm", "1/11"),
    (datetime(2026, 1, 11), "m/d;@", "1/11"),
    (datetime(2026, 9, 1), "mmm-yy", "September 2026"),
    (datetime(2026, 9, 1), "mmmm", "September"),
    (datetime(2026, 11, 30), "dddd", "Monday"),
    (datetime(2026, 11, 30, 8, 15), "h:mm", "08:15"),
    (5.1, "0.00", "5.10"), (12, "General", "12"), (12.0, "General", "12"), (0.1 + 0.2, "General", "0.3"),
    (1234567890123, "General", "1234567890123"), (True, "General", "TRUE"), ("  Unit 1 ", "General", "Unit 1"),
    ("#REF!", "General", ""),
])
def test_excel_cells_are_read_as_the_sheet_shows_them(value, number_format, expected):
    def build(book):
        book.active["A1"], book.active["B1"] = value, "end"
        book.active["A1"].number_format = number_format

    assert next(csv.reader(io.StringIO(office_reader.excel_csv(_xlsx(build)))))[0] == expected


def test_a_year_excel_does_not_show_never_moves_a_lesson_out_of_the_school_year():
    from src.lms_agents.tools.class_pacing import planned_date
    assert planned_date("1/11", 2026) == "2027-01-11"


def test_a_unit_guide_in_excel_names_units_and_months():
    def build(book):
        book.active.append(["Unit #", "Unit name", "# of lessons", "Days", "Month"])
        for number, name, month in ((1, "Decimals", 9), (2, "Ratios", 10), (3, "Percents", 11)):
            book.active.append([number, name, 4, 14, datetime(2026, month, 1)])
            book.active.cell(row=number + 1, column=5).number_format = "mmm-yy"

    guide = sync.drive_signals(office_reader.excel_csv(_xlsx(build)), is_csv=True)["units_guide"]
    assert [(unit["number"], unit["name"], unit["months"]) for unit in guide["units"]] == [
        (1, "Decimals", ["September"]), (2, "Ratios", ["October"]), (3, "Percents", ["November"])]


def test_the_first_sheet_that_is_not_hidden_is_read_whatever_size_the_file_claims():
    def build(book):
        hidden = book.active
        hidden.append(["Module", "Lesson"])
        sheet = book.create_sheet("Pacing")
        for row in (["Unit", "Lesson"], ["Unit 1", "Place value"], ["Unit 1", "Rounding"]):
            sheet.append(row)
        sheet["Z400"].number_format = "0.00"   # formatting far below the last row is not content
        hidden.sheet_state = "hidden"
        book.active = 1

    body = _xlsx(build)
    # Some programs write a sheet's size as one cell.
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(body)) as package, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as changed:
        for entry in package.namelist():
            content = package.read(entry)
            if entry == "xl/worksheets/sheet2.xml":
                assert b'ref="A1:Z400"' in content
                content = content.replace(b'ref="A1:Z400"', b'ref="A1"')
            changed.writestr(entry, content)
    assert office_reader.excel_csv(out.getvalue()) == "Unit,Lesson\nUnit 1,Place value\nUnit 1,Rounding\n"


# ---------------------------------------------------------------- files that cannot be read


def _bomb(name: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr(name, b"0" * (office_reader.MAX_UNPACKED_BYTES + 1))
    return out.getvalue()


@pytest.mark.parametrize("mime, body, code", [
    (sync.WORD, b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 password protected", "unreadable_word"),
    (sync.EXCEL, b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 password protected", "unreadable_excel"),
    (sync.WORD, _docx(_lesson_plan)[:-400], "unreadable_word"),   # a download cut short
    (sync.EXCEL, _xlsx(_pacing_book)[:-400], "unreadable_excel"),
    (sync.WORD, _xlsx(_pacing_book), "unreadable_word"),
    (sync.EXCEL, _docx(_lesson_plan), "unreadable_excel"),
    (sync.WORD, _docx(lambda document: None), "unreadable_word"),
    (sync.EXCEL, _xlsx(lambda book: None), "unreadable_excel"),
    (sync.WORD, _bomb("word/document.xml"), "too_large"),
    (sync.EXCEL, _bomb("xl/worksheets/sheet1.xml"), "too_large"),
])
def test_a_file_lulia_cannot_read_says_why(mime, body, code):
    with pytest.raises(sync.SyncError) as error:
        sync._file_text(mime, body)
    assert error.value.code == code


# ---------------------------------------------------------------- from Drive to Next Week and Curriculum


class OfficeDrive:
    """A folder of uploaded files. Drive refuses to export any of them."""

    def __init__(self):
        self.files = {"plan": (sync.WORD, "Unit 3 plans.docx", _docx(_lesson_plan)),
                      "pacing": (sync.EXCEL, "6th grade pacing.xlsx", _xlsx(_pacing_book)),
                      "old": ("application/msword", "Old plans.doc", b"")}
        self.version, self.downloads, self.listing = "1", [], ""

    def _meta(self, file_id):
        if file_id == "folder":
            return {"id": "folder", "name": "Planning", "version": "1", "mimeType": sync.DRIVE_FOLDER}
        mime, name, _ = self.files[file_id]
        return {"id": file_id, "name": name, "version": self.version, "mimeType": mime, "parents": ["folder"]}

    async def json(self, method, url, params):
        assert params["supportsAllDrives"] == "true"
        return self._meta(url.rsplit("/", 1)[1])

    async def pages(self, url, key, params):
        self.listing = params["q"]
        return [self._meta(file_id) for file_id in self.files]

    async def request(self, method, url, params):
        assert not url.endswith("/export"), "Drive cannot export an uploaded file"
        assert params == {"alt": "media", "supportsAllDrives": "true"}
        file_id = url.rsplit("/", 1)[1]
        self.downloads.append(file_id)
        return httpx.Response(200, content=self.files[file_id][2])


@pytest.fixture
def office(monkeypatch):
    from fastapi.testclient import TestClient

    from src.lms_agents.main import app
    from src.lms_agents.tools import google_connections
    from tests.test_drive_grounding import _fixed_embeddings
    from tests.test_print_for_class import _sql
    from tests.test_scan_batches import _auth, _new_class, _register

    teacher = _register("office-files")
    class_id = _new_class(teacher)
    _sql("""INSERT INTO google_integration_connections
            (teacher_id,provider,google_subject,email,encrypted_tokens,granted_scopes,revision)
            VALUES (%s,'drive','fixture','teacher@example.test','fixture','{}',gen_random_uuid())""", teacher["teacher_id"])
    drive = OfficeDrive()
    monkeypatch.setattr(google_connections, "provider_enabled", lambda provider: provider == "drive")

    async def fake_api(*_args, **_kwargs):
        return drive

    def no_model(*_args, **_kwargs):
        raise AssertionError("a Word or Excel plan is read without a model")

    monkeypatch.setattr(sync, "api_for", fake_api)
    monkeypatch.setattr(sync, "_drive_calendar", no_model)
    _fixed_embeddings(monkeypatch)
    client = TestClient(app, headers=_auth(teacher))
    return client, drive, teacher["teacher_id"], class_id


BASE = "/api/v1/integrations/google"


def _choose(client, class_id, file_id):
    return client.put(f"{BASE}/drive/sources", json={"class_id": class_id, "external_id": file_id})


def _refresh(client, source):
    result = client.post(f"{BASE}/sources/{source['id']}/refresh")
    assert result.status_code == 200, result.text
    return result.json()


def test_a_chosen_word_plan_becomes_a_next_week_suggestion_and_the_classs_own_passages(office):
    from tests.test_print_for_class import _sql
    client, drive, teacher_id, class_id = office
    chosen = _choose(client, class_id, "plan")
    assert chosen.status_code == 200, chosen.text
    assert _refresh(client, chosen.json()["source"]) == {"updated": 1, "failed": 0}
    suggestions = client.get(f"{BASE}/recommendations", params={"class_id": class_id}).json()["recommendations"]
    assert [row["kind"] for row in suggestions] == ["pacing"] and "Unit 3 plans" in suggestions[0]["detail"]
    passages = _sql("""SELECT kc.content, kc.section_heading FROM knowledge_chunks kc JOIN knowledge_sources ks USING (source_id)
                        WHERE ks.teacher_id = %s AND ks.class_id = %s""", teacher_id, class_id)
    assert any("evaporation" in content and heading == "Lesson 1: Water cycle" for content, heading in passages)
    # Unchanged in Drive: not downloaded again. Changed: read again.
    assert _refresh(client, chosen.json()["source"])["updated"] == 1 and drive.downloads == ["plan"]
    drive.version = "2"
    assert _refresh(client, chosen.json()["source"])["updated"] == 1 and drive.downloads == ["plan", "plan"]


def test_a_chosen_excel_pacing_sheet_becomes_the_draft_and_the_classs_pacing(office):
    client, _drive, teacher_id, class_id = office
    source = _choose(client, class_id, "pacing").json()["source"]
    assert _refresh(client, source) == {"updated": 1, "failed": 0}
    listed = {row["external_id"]: row for row in client.get(f"{BASE}/sources").json()["sources"]}
    assert listed["pacing"]["has_pacing"]
    draft = client.get(f"{BASE}/sources/{source['id']}/pacing").json()["preview"]
    assert [unit["name"] for unit in draft["units"]] == ["Module 3: Ratios"]
    assert [lesson["title"] for lesson in draft["units"][0]["lessons"]] == ["Ratio language", "Unit rates", "Module 3 test"]
    offer = sync.drive_pacing_offer(teacher_id, class_id, date(2026, 11, 30))
    assert (offer["lessons"], offer["dated"], offer["status"]) == (3, True, "new")
    assert [day["title"] for day in offer["week"]["days"]] == ["Ratio language", "Unit rates", "Module 3 test"]
    used = client.post(f"{BASE}/sources/{source['id']}/pacing/use")
    assert used.status_code == 200 and used.json()["lessons"] == 3


def test_a_linked_folder_lists_word_and_excel_files_and_old_formats_stay_out(office):
    client, drive, _teacher_id, class_id = office
    folder = _choose(client, class_id, "folder").json()["source"]
    assert _refresh(client, folder) == {"updated": 3, "failed": 0}
    for mime in (sync.WORD, sync.EXCEL):
        assert f"mimeType = '{mime}'" in drive.listing
    listed = {row["external_id"] for row in client.get(f"{BASE}/sources").json()["sources"]}
    assert listed == {"folder", "plan", "pacing"} and sorted(drive.downloads) == ["pacing", "plan"]
    refused = _choose(client, class_id, "old")
    assert refused.status_code == 422 and "Word or Excel" in refused.text


def test_an_unreadable_file_keeps_its_last_good_reading(office):
    client, drive, _teacher_id, class_id = office
    source = _choose(client, class_id, "pacing").json()["source"]
    _refresh(client, source)
    drive.files["pacing"] = (sync.EXCEL, "6th grade pacing.xlsx", b"locked")
    drive.version = "2"
    assert _refresh(client, source) == {"updated": 0, "failed": 1}
    listed = client.get(f"{BASE}/sources").json()["sources"][0]
    assert listed["error"] == "unreadable_excel" and listed["has_pacing"]


def test_a_download_over_the_size_limit_is_refused(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(sync, "MAX_SOURCE_BYTES", 1_000)
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=b"x" * 1_001))
    monkeypatch.setattr(sync, "httpx", SimpleNamespace(
        AsyncClient=lambda **kw: httpx.AsyncClient(transport=transport, **kw), Response=httpx.Response, HTTPError=httpx.HTTPError))

    class Api(sync.GoogleAPI):
        async def json(self, method, url, **kwargs):
            return {"id": "plan", "name": "Plans.docx", "version": "1", "mimeType": sync.WORD}

    source = {"external_id": "plan", "teacher_id": "t", "version": None, "data": {}, "directly_selected": True}
    with pytest.raises(sync.SyncError) as error:
        asyncio.run(sync._read_drive(Api("fixture"), source))
    assert error.value.code == "too_large"
