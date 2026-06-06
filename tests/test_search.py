from unittest.mock import MagicMock
from app.search import keyword_filter, merge_results

def test_keyword_filter_matches_cause():
    records = [
        {"id": "1", "cause": "depth sensor failure on glass", "failure_type": "Perception Failure", "robot_task": "grasping"},
        {"id": "2", "cause": "motor burnout", "failure_type": "Hardware Failure", "robot_task": "locomotion"},
    ]
    result = keyword_filter(records, "depth sensor")
    assert len(result) == 1
    assert result[0]["id"] == "1"

def test_keyword_filter_case_insensitive():
    records = [{"id": "1", "cause": "Depth Sensor Error", "failure_type": "Perception Failure", "robot_task": "grasping"}]
    result = keyword_filter(records, "depth sensor")
    assert len(result) == 1

def test_merge_results_deduplicates():
    a = [{"id": "1", "score": 0.9}, {"id": "2", "score": 0.7}]
    b = [{"id": "1", "score": 0.8}, {"id": "3", "score": 0.6}]
    merged = merge_results(a, b)
    ids = [r["id"] for r in merged]
    assert ids.count("1") == 1
    assert len(merged) == 3
