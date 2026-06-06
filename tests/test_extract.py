import json
from unittest.mock import MagicMock, patch
from pipeline.extract import parse_claude_response, validate_record, extract_from_paper

VALID_FAILURE_TYPES = [
    "Perception Failure", "Planning Failure", "Control Failure",
    "Sim-to-Real Gap", "Distribution Shift", "Reward Misspecification",
    "Data Quality Issue", "Hardware Failure", "Task Specification Failure",
]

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
    """extract_from_paper must upsert a row into papers before inserting failure records."""
    supabase = MagicMock()
    supabase.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = []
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

    calls = supabase.table.call_args_list
    table_names = [c.args[0] for c in calls]
    assert "papers" in table_names
