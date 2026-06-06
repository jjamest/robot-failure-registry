from unittest.mock import MagicMock, patch
from pipeline.collect import extract_relevant_sections, sanitize_arxiv_id

def test_extract_relevant_sections_finds_limitations():
    text = """
1 Introduction
Some intro text.

5 Limitations
Our system failed on transparent objects. We could not handle occlusion.

6 Conclusion
We presented a method.
"""
    result = extract_relevant_sections(text)
    assert "transparent objects" in result
    assert "occlusion" in result

def test_extract_relevant_sections_finds_discussion():
    text = """
4 Discussion
The failure was caused by sim-to-real gap.

5 Conclusion
Done.
"""
    result = extract_relevant_sections(text)
    assert "sim-to-real gap" in result

def test_extract_relevant_sections_returns_none_when_no_headers():
    text = "This paper presents a method for grasping. Results show 95% success rate."
    result = extract_relevant_sections(text)
    assert result is None

def test_sanitize_arxiv_id():
    assert sanitize_arxiv_id("2301.12345v2") == "2301.12345"
    assert sanitize_arxiv_id("2301.12345") == "2301.12345"
