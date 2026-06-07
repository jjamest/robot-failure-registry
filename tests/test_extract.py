import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch
from pipeline.extract import parse_claude_response, validate_record, extract_from_paper
from pipeline.prompts import VALID_FAILURE_TYPES

def test_parse_claude_response_valid():
    raw = json.dumps([{
        "failure_type": "Perception Failure",
        "robot_task": "grasping",
        "cause": "Depth sensor failed on transparent surfaces",
        "attempted_solutions": None,
        "outcome": None,
        "source": "Section: Limitations",
        "source_type": "arxiv",
        "keywords": ["depth", "transparent"],
    }])
    records = parse_claude_response(raw)
    assert len(records) == 1
    assert records[0]["failure_type"] == "Perception Failure"

def test_parse_claude_response_with_markdown_fence():
    raw = '```json\n[{"failure_type": "Control Failure", "robot_task": "locomotion", "cause": "Gain instability", "attempted_solutions": null, "outcome": null, "source": "Sec 4", "source_type": "arxiv", "keywords": []}]\n```'
    records = parse_claude_response(raw)
    assert len(records) == 1

def test_parse_claude_response_invalid_json():
    records = parse_claude_response("not json at all")
    assert records == []

def test_validate_record_rejects_invalid_failure_type():
    record = {
        "failure_type": "Unknown Failure",
        "robot_task": "grasping",
        "source": "Sec 5",
        "source_type": "arxiv",
    }
    assert validate_record(record) is False

def test_validate_record_accepts_valid():
    record = {
        "failure_type": "Hardware Failure",
        "robot_task": "navigation",
        "source": "Sec 3",
        "source_type": "arxiv",
    }
    assert validate_record(record) is True

def test_validate_record_rejects_missing_required_fields():
    record = {"failure_type": "Hardware Failure"}
    assert validate_record(record) is False

def test_extract_from_paper_upserts_papers_table():
    """extract_from_paper must upsert into papers with correct payload before inserting failure records."""
    papers_mock = MagicMock()
    failure_mock = MagicMock()
    failure_mock.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = []

    def table_side_effect(name):
        return papers_mock if name == "papers" else failure_mock

    supabase = MagicMock()
    supabase.table.side_effect = table_side_effect

    claude = MagicMock()
    claude.messages.create.return_value.stop_reason = "end_turn"
    claude.messages.create.return_value.content = [MagicMock(text='[{"failure_type": "Hardware Failure", "robot_task": "navigation", "cause": "motor burned", "source": "Sec 3", "source_type": "arxiv"}]')]

    paper = {
        "arxiv_id": "2401.00001",
        "title": "Test Paper",
        "abstract": "This paper studies robot failures.",
        "authors": ["Alice", "Bob"],
        "pdf_url": "https://arxiv.org/pdf/2401.00001",
        "relevant_text": "Motor burned during navigation test.",
    }

    extract_from_paper(paper, claude, supabase)

    papers_mock.upsert.assert_called_once_with(
        {
            "arxiv_id": "2401.00001",
            "title": "Test Paper",
            "abstract": "This paper studies robot failures.",
            "authors": ["Alice", "Bob"],
            "pdf_url": "https://arxiv.org/pdf/2401.00001",
        },
        on_conflict="arxiv_id",
    )


from pipeline.extract import screen_paper


def _make_claude_mock(decision_json: str, stop_reason: str = "end_turn"):
    claude = MagicMock()
    claude.messages.create.return_value.stop_reason = stop_reason
    claude.messages.create.return_value.content = [MagicMock(text=decision_json)]
    return claude


def test_screen_paper_returns_true_for_include():
    claude = _make_claude_mock('{"decision": "include", "reason": "Reports real-world failures."}')
    paper = {"arxiv_id": "2401.00002", "title": "T", "abstract": "A"}
    assert screen_paper(paper, claude) is True


def test_screen_paper_returns_false_for_exclude():
    claude = _make_claude_mock('{"decision": "exclude", "reason": "Uses constructed scenarios to demo a framework."}')
    paper = {"arxiv_id": "2401.00003", "title": "T", "abstract": "A"}
    assert screen_paper(paper, claude) is False


def test_screen_paper_fails_open_on_unparseable_response():
    claude = _make_claude_mock("not json at all")
    paper = {"arxiv_id": "2401.00004", "title": "T", "abstract": "A"}
    assert screen_paper(paper, claude) is True


def test_screen_paper_fails_open_on_api_error():
    claude = MagicMock()
    claude.messages.create.side_effect = Exception("API down")
    paper = {"arxiv_id": "2401.00005", "title": "T", "abstract": "A"}
    assert screen_paper(paper, claude) is True


def test_extract_from_paper_skips_extraction_when_screened_out():
    """extract_from_paper must not call Claude for extraction when screening excludes the paper."""
    papers_mock = MagicMock()
    failure_mock = MagicMock()
    failure_mock.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = []

    def table_side_effect(name):
        return papers_mock if name == "papers" else failure_mock

    supabase = MagicMock()
    supabase.table.side_effect = table_side_effect

    claude = MagicMock()
    claude.messages.create.return_value.stop_reason = "end_turn"
    claude.messages.create.return_value.content = [
        MagicMock(text='{"decision": "exclude", "reason": "Uses constructed scenarios."}')
    ]

    paper = {
        "arxiv_id": "2401.00006",
        "title": "Test Framework Paper",
        "abstract": "We propose a framework and demonstrate it on curated failure scenarios.",
        "authors": ["Alice"],
        "pdf_url": "https://arxiv.org/pdf/2401.00006",
        "relevant_text": "Some text.",
    }

    inserted = extract_from_paper(paper, claude, supabase)

    assert inserted == 0
    # Only the screening call should have happened — not a second call for extraction
    assert claude.messages.create.call_count == 1
    failure_mock.insert.assert_not_called()


def test_extract_from_paper_proceeds_when_screened_in():
    """extract_from_paper must call Claude for extraction when screening includes the paper."""
    papers_mock = MagicMock()
    failure_mock = MagicMock()
    failure_mock.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = []

    def table_side_effect(name):
        return papers_mock if name == "papers" else failure_mock

    supabase = MagicMock()
    supabase.table.side_effect = table_side_effect

    claude = MagicMock()
    screening_response = MagicMock(stop_reason="end_turn", content=[MagicMock(text='{"decision": "include", "reason": "Reports real failures."}')])
    extraction_response = MagicMock(stop_reason="end_turn", content=[MagicMock(text='[{"failure_type": "Hardware Failure", "robot_task": "navigation", "cause": "motor burned", "source": "Sec 3", "source_type": "arxiv"}]')])
    claude.messages.create.side_effect = [screening_response, extraction_response]

    paper = {
        "arxiv_id": "2401.00007",
        "title": "Real Deployment Paper",
        "abstract": "We deployed our system and report failures encountered.",
        "authors": ["Bob"],
        "pdf_url": "https://arxiv.org/pdf/2401.00007",
        "relevant_text": "Motor burned during navigation test.",
    }

    inserted = extract_from_paper(paper, claude, supabase)

    assert inserted == 1
    assert claude.messages.create.call_count == 2


def test_extract_from_paper_skips_already_screened_out_ids_without_calling_claude():
    """extract_from_paper must skip screen_paper entirely (no Claude call) for ids already known excluded."""
    papers_mock = MagicMock()
    failure_mock = MagicMock()
    failure_mock.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = []

    def table_side_effect(name):
        return papers_mock if name == "papers" else failure_mock

    supabase = MagicMock()
    supabase.table.side_effect = table_side_effect

    claude = MagicMock()

    paper = {
        "arxiv_id": "2401.00008",
        "title": "Previously Excluded Paper",
        "abstract": "Some abstract.",
        "authors": ["Carol"],
        "pdf_url": "https://arxiv.org/pdf/2401.00008",
        "relevant_text": "Some text.",
    }

    inserted = extract_from_paper(paper, claude, supabase, excluded_ids={"2401.00008"})

    assert inserted == 0
    claude.messages.create.assert_not_called()
    failure_mock.insert.assert_not_called()


from pipeline.extract import load_screened_excluded_ids


def test_load_screened_excluded_ids_parses_log_file():
    with tempfile.NamedTemporaryFile(mode="w", suffix=".log", delete=False, newline="") as f:
        f.write("2401.00001\tSome Title\tUses constructed scenarios.\n")
        f.write("2401.00002\tAnother Title\tSurvey paper.\n")
        path = Path(f.name)

    try:
        ids = load_screened_excluded_ids(path)
        assert ids == {"2401.00001", "2401.00002"}
    finally:
        path.unlink()


def test_load_screened_excluded_ids_returns_empty_set_when_file_missing():
    ids = load_screened_excluded_ids(Path("does_not_exist_screening.log"))
    assert ids == set()
