"""Tests de l'expérience de regroupement des résultats par section."""
from langchain_core.documents import Document

from odoo_assistant.benchmark.dataset import parse_question
from odoo_assistant.benchmark.sections import GroupedSearcher, build_report, compare, distinct_sections


def chunk(section: str, part: int) -> Document:
    return Document(page_content=f"{section} {part}", metadata={
        "version": "18.0", "doc_id": "orm", "section": section, "chunk_id": f"{section}-{part}"})


class FakeSearcher:
    """Deux morceaux de la section A passent avant la bonne section C."""

    RESULTS = [chunk("A", 1), chunk("A", 2), chunk("B", 1), chunk("A", 3), chunk("C", 1)]

    def search(self, query, version=None, k=5, mode="hybrid"):
        return self.RESULTS[:k]


QUESTION = parse_question({
    "id": "R18-01", "question": "q", "query_en": "q", "lang": "en", "version": "18.0",
    "type": "recherche", "expected_tool": "search_docs",
    "references": [{"version": "18.0", "doc_id": "orm", "section": "C"}],
    "reference_answer": "r",
})


def test_grouped_search_keeps_one_chunk_per_section():
    results = GroupedSearcher(FakeSearcher()).search("q", k=3)
    assert [doc.metadata["chunk_id"] for doc in results] == ["A-1", "B-1", "C-1"]


def test_grouping_moves_the_right_section_up():
    lines = {(line["variant"], line["mode"]): line for line in compare(FakeSearcher(), [QUESTION], ["hybrid"])}
    assert lines["sans regroupement", "hybrid"]["mrr"] == 1 / 5
    assert lines["par section", "hybrid"]["mrr"] == 1 / 3


def test_distinct_sections_in_the_top_k():
    assert distinct_sections(FakeSearcher(), [QUESTION], "hybrid") == 3
    assert distinct_sections(GroupedSearcher(FakeSearcher()), [QUESTION], "hybrid") == 3


def test_report_lists_both_variants():
    results, markdown = build_report(compare(FakeSearcher(), [QUESTION], ["hybrid"]), 1)
    assert len(results["results"]) == 2
    assert "sans regroupement" in markdown and "par section" in markdown
