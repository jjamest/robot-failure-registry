import json
from unittest.mock import MagicMock, patch
from pipeline.extract import parse_claude_response, validate_record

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
