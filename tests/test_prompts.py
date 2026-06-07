from pipeline.prompts import build_extraction_prompt, VALID_FAILURE_TYPES


def test_prompt_contains_all_failure_types():
    system, user = build_extraction_prompt("some paper text")
    combined = system + user
    for ft in VALID_FAILURE_TYPES:
        assert ft in combined, f"Missing failure type in prompt: {ft}"

def test_prompt_contains_paper_text():
    text = "unique_sentinel_paper_text_xyz"
    system, user = build_extraction_prompt(text)
    assert text in user

def test_prompt_requests_json_array():
    system, user = build_extraction_prompt("some text")
    combined = system + user
    assert "JSON" in combined or "json" in combined

def test_prompt_returns_tuple():
    result = build_extraction_prompt("some text")
    assert isinstance(result, tuple)
    assert len(result) == 2

def test_empty_array_rule_present():
    system, _ = build_extraction_prompt("some text")
    assert "[]" in system


from pipeline.prompts import build_screening_prompt


def test_screening_prompt_returns_tuple():
    result = build_screening_prompt("Some Title", "Some abstract.")
    assert isinstance(result, tuple)
    assert len(result) == 2

def test_screening_prompt_contains_title_and_abstract():
    system, user = build_screening_prompt("unique_title_sentinel", "unique_abstract_sentinel")
    assert "unique_title_sentinel" in user
    assert "unique_abstract_sentinel" in user

def test_screening_prompt_requests_decision_json():
    system, user = build_screening_prompt("Title", "Abstract")
    combined = system + user
    assert "decision" in combined
    assert "include" in combined
    assert "exclude" in combined
