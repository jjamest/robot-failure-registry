from pipeline.prompts import build_extraction_prompt

VALID_FAILURE_TYPES = [
    "Perception Failure",
    "Planning Failure",
    "Control Failure",
    "Sim-to-Real Gap",
    "Distribution Shift",
    "Reward Misspecification",
    "Data Quality Issue",
    "Hardware Failure",
    "Task Specification Failure",
]

def test_prompt_contains_all_failure_types():
    prompt = build_extraction_prompt("some paper text")
    for ft in VALID_FAILURE_TYPES:
        assert ft in prompt, f"Missing failure type in prompt: {ft}"

def test_prompt_contains_paper_text():
    text = "unique_sentinel_paper_text_xyz"
    prompt = build_extraction_prompt(text)
    assert text in prompt

def test_prompt_requests_json_array():
    prompt = build_extraction_prompt("some text")
    assert "JSON" in prompt or "json" in prompt
