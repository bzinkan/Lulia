"""Source-aware writing, review and stable classroom evidence."""
from src.lms_agents.crews import assignment_crew as crew
from src.lms_agents.tools import humanities_work as hw


def test_asking_for_missing_paragraph_is_a_defect():
    result = crew._detect_bad_paragraph_refs({"questions": [{"question_number": 1, "question_text": "What happens in paragraph 6?"}]})
    assert result and "6" in result[0]
    assert crew._detect_bad_paragraph_refs({"questions": [{"question_text": "According to the passage, what changes?"}]})
    assert hw.evidence_errors({"humanities_activity": "paired_texts", "sources": [], "questions": []})
    assert not crew._detect_bad_paragraph_refs({"questions": [{"question_text": "Write a paragraph explaining your answer."}]})


def test_reopened_legacy_reading_uses_the_same_units_and_saved_key():
    from src.lms_agents.tools.assignment_pdf import html_for
    content = {"title": "Reading", "passage": {"title": "Wind", "genre": "poetry", "source": "Old edition",
               "text": "Grass bends.\n\n    Trees sway."}, "questions": [{"question_number": 1, "question_text": "What moves in line 2?", "answer": "Leaves."}]}
    row = {"output_template_id": "reading_comprehension", "content_json": content,
           "file_paths": {"student_html": "<p>Old rendering</p>", "answer_key_html": "<p>Old key</p>"},
           "answer_key": {"answer_key": [{"question_number": 1, "correct_answer": "Trees."}]}}
    html = html_for(row, "student")
    assert 'data-source-layout="2"' in html and "Old edition" in html and ">2</span>    Trees sway." in html
    assert "Trees.</span>" in html_for(row, "teacher")
    assert not crew._detect_bad_paragraph_refs(content)
    content["questions"][0]["question_text"] = "What happens in line 7?"
    assert crew._detect_bad_paragraph_refs(content)


def test_readability_only_advises_on_original_prose():
    prose = "Institutional consolidation precipitated consequential administrative reorganization. " * 24
    report = hw.readability_advisory({"passage": {"text": prose, "source": "Lulia original"}}, "6")
    assert report["grade_estimate"] > 8 and report["review"]
    assert hw.readability_advisory({"passage": {"text": prose, "source": "Douglass, 1852"}}, "6") is None
    assert hw.readability_advisory({"sources": [{"text": prose}], "passage": {"text": prose}}, "6") is None


def test_humanities_rubric_is_bound_to_culminating_item():
    content = {"questions": [{"question_number": 1}, {"question_number": 2}]}
    hw.attach_writing_rubric(content, "classroom_dbq")
    assert content["analytic_rubric"]["question_number"] == 2
    assert content["questions"][1]["points"] == content["analytic_rubric"]["total_points"]
    assert "points" not in content["questions"][0]


def test_map_has_verified_feature_names_for_the_key_and_print():
    from src.lms_agents.tools.humanities_maps import MAPS, render, feature_issues
    from src.lms_agents.tools.visual_renderer import render_visual
    for map_id, map_data in MAPS.items():
        first = next(iter(map_data["features"]))
        visual = {"type": "historical_map", "map_id": map_id, "feature_ids": [first]}
        svg = render(visual)
        assert "<svg" in svg and "<desc>" in svg and map_data["date"] in svg
        assert map_data["features"][first][0] in svg and map_data["attribution"] in svg
        assert map_data["date"] in render_visual(visual)
        assert not feature_issues(visual)
        assert feature_issues({**visual, "feature_ids": ["not-on-the-map"]})
        order = {"humanities_map_id": map_id}
        sheet = {"questions": [{"question_number": 1, "visual": visual}]}
        key = {"answer_key": [{"question_number": 1, "correct_answer": "Los Angeles"}]}
        hw.update_key(sheet, key)
        assert hw.requested_map_errors(order, sheet, key)
        key["answer_key"][0]["correct_answer"] = map_data["features"][first][0]
        assert not hw.requested_map_errors(order, sheet, key)
        assert hw.requested_map_errors(order, {"questions": []}, {})


def test_legacy_source_credit_falls_back_to_attribution():
    from src.lms_agents.tools.humanities_sources import read_sources
    from src.lms_agents.tools.template_renderer import passage_paragraphs
    passage = {"attribution":"Collected edition, 1895", "text":"The grass bends."}
    assert read_sources({"passage":passage})[0]["attribution"] == passage["attribution"]
    assert passage_paragraphs(passage)[1] == passage["attribution"]


def test_legacy_questions_check_only_quotations_claimed_as_evidence():
    poem = {"genre":"poem", "text":"The grass bends.\nThe reeds shiver."}
    def issues(stem, **question):
        return crew._detect_bad_paragraph_refs({"passage":poem, "questions":[{"question_text":stem, **question}]})
    assert issues("In line 2, what does “grass bends” suggest?")         # real words, wrong line
    assert issues("What does the phrase 'iron doors' mean in the poem?")
    assert not issues("In line 2, what does “reeds shiver” suggest?")
    assert not issues("Write a sentence using “iron doors”.")
    assert not issues("Compare the passage to the statement “Art lasts forever”.")
    assert not issues("Which phrase appears in the poem: “iron doors” or “reeds shiver”?")
    assert not issues("In line 2, what does “reeds shiver” suggest? A) ‘iron doors’ B) ‘cold air’")
    assert issues("In line 2 the poet writes ‘iron doors’. Which of the following best describes its tone?")
    assert not issues("Which phrase appears in the poem?", options=["iron doors", "reeds shiver"])
    assert not issues("In the poem, what does the wind represent?", answer="An opening, not 'iron doors'.")


def test_missing_and_question_specific_legacy_passages():
    def issues(stem, passage=None, **content):
        return crew._detect_bad_paragraph_refs({**content, "questions":[{"question_number":1, "question_text":stem, "passage":passage}]})
    assert issues("What is the main idea of the passage?")
    assert issues("Which theme best describes the poem?")
    assert not issues("Choose a poem. Discuss the poem you chose.")
    assert not issues("What followed the passage of the Civil Rights Act?")
    assert not issues("In paragraph 2, what does “shiver” mean?", "Wind rises.\n\nReeds shiver.")
    assert issues("In paragraph 2, what does “rises” mean?", "Wind rises.\n\nReeds shiver.")
    assert issues("What does “iron doors” suggest in the passage?", "Wind rises.")
    assert not issues("Read the passage: The reeds shiver. In the passage, what does “shiver” suggest?")
    assert issues("Read the passage: The reeds shiver. In the passage, what does “iron doors” suggest?")
    assert not issues("Read the passage: “The reeds shiver.” In the passage, what does “shiver” suggest?")


STORY = {"text": "The sun’s light warmed the cold ground. Maya ran to the garden.\n\n"
                 "She saw a tiny green shoot. “It grew!” she said, and she smiled."}


def test_a_quotation_is_the_readings_words_however_it_is_typed():
    from src.lms_agents.tools.humanities_sources import quote_in, same_words

    def issues(stem):
        return crew._detect_bad_paragraph_refs({"passage": STORY, "questions": [{"question_number": 1, "question_text": stem}]})
    assert not issues('In the passage, what does "the sun\'s light" do?')          # a straight apostrophe, a curly one in the story
    assert not issues('In the passage, what does "Warmed the cold ground" tell you?')   # a capital the story does not have
    assert not issues('In paragraph 1, the sun "warmed ... ground." What season is it?')  # words left out
    assert not issues('In paragraph 2, Maya says "[the shoot] grew!" Why is she glad?')  # a word put in
    assert not issues("In the passage, what does “warmed the cold ground” tell you?")
    assert issues('In the passage, what does "warmed the wet ground" tell you?')        # still not the story's words
    assert issues('In paragraph 1, the sun "ground ... warmed" the garden. Why?')       # left-out words keep their order
    assert issues('In paragraph 2, what does "warmed the cold ground" tell you?')       # the wrong paragraph
    assert quote_in("Neither I…nor you", "Neither I nor you") and not quote_in("nor I", "Neither I nor you:")
    assert same_words("“The Secret Garden.”", "the secret garden") and not same_words("", "")


def test_a_documents_quotation_is_matched_the_same_way():
    from src.lms_agents.tools.humanities_sources import validate_evidence
    content = {"humanities_activity": "close_reading",
               "sources": [{"id": "wind", "title": "Who Has Seen the Wind?", "unit": "line",
                            "text": "Who has seen the wind?\nNeither I nor you:"}],
               "questions": [{"question_number": 1, "evidence_refs": [{"source_id": "wind", "start": 1, "end": 2,
                                                                         "quote": "who has seen the wind"}],
                              "question_text": "In Document A, lines 1-2, the speaker says ‘neither I nor you.’ Why?"}]}
    assert validate_evidence(content) == []
    content["questions"][0]["question_text"] = "In Document A, lines 1-2, the speaker says ‘neither you nor I.’ Why?"
    assert validate_evidence(content) == ["Question 1 uses a quotation outside its cited text."]


def test_an_ordinary_sheet_with_a_reading_slip_is_still_saved(monkeypatch):
    """The checker sends a slip back; the save never loses the sheet. A file quiz whose reading was a picture
    keeps "the passage" in its questions."""
    from tests.test_chat_first_phase0 import TEACHER_ID, _FakeConn
    sink = []
    monkeypatch.setattr(crew, "get_connection", lambda: _FakeConn(sink))
    for content in ({"title": "Quiz", "questions": [{"question_number": 1, "question_text": "What is the main idea of the passage?"}]},
                    {"title": "Story", "passage": STORY, "questions": [{"question_number": 1,
                     "question_text": 'In paragraph 2, what does "warmed the cold ground" tell you?'}]}):
        crew._store_assignment({"teacher_id": TEACHER_ID, "work_order_id": "Q-1", "output_template_id": "quiz_test"},
                               content, {"answer_key": []}, {}, {"student_html": "<p>s</p>", "answer_key_html": "<p>k</p>"})
    assert sum("INSERT INTO assignments" in sql for sql, _ in sink) == 2


def test_a_change_is_not_refused_for_a_slip_the_sheet_already_had():
    import copy

    from src.lms_agents.tools import assignment_refiner as refiner
    from tests.test_chat_first_phase1 import _q
    old = {"title": "Maya's garden", "passage": STORY, "questions": [
        _q(1, 'In paragraph 1, what does "warmed the wet ground" tell you?', "It was warm.", "easy", code="RL.3.1"),
        _q(2, "In paragraph 2, what did Maya see?", "A green shoot.", "easy", code="RL.3.1"),
        _q(3, "Why is Maya happy?", "Her plant grew.", "medium", code="RL.3.1")]}
    new = copy.deepcopy(old)
    new["questions"][2]["question_text"] = "In paragraph 2, why is Maya happy?"
    intent = refiner.parse_intent("change question 3", "worksheet", 3)
    _, _, errors = refiner.normalize_and_check(old, new, intent)
    assert errors == []
    new["questions"][2]["question_text"] = 'In paragraph 2, what does "a big red shoot" show?'
    _, _, errors = refiner.normalize_and_check(old, new, intent)
    assert errors == ["Question 3 uses a quotation outside its cited reading: 'a big red shoot'."]
