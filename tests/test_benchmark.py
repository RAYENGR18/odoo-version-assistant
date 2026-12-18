import json

import pytest
from langchain_core.documents import Document

from odoo_assistant import config
from odoo_assistant.benchmark.dataset import (
    check_questions, known_sections, load_questions, parse_question,
)
from odoo_assistant.benchmark.metrics import (
    combined_rank, first_hit_rank, reciprocal_rank, summarize,
)
from odoo_assistant.benchmark.report import markdown_table
from odoo_assistant.benchmark.retrieval import build_report, evaluate, rank_question


def make_question(**changes) -> dict:
    """Question valide, modifiable champ par champ pour chaque test."""
    question = {
        "id": "R18-01", "question": "Comment définir un champ calculé ?",
        "query_en": "define a computed field", "lang": "fr", "version": "18.0",
        "type": "recherche", "expected_tool": "search_docs",
        "references": [{"version": "18.0", "doc_id": "developer/reference/backend/orm",
                        "section": "ORM API > Computed Fields"}],
        "reference_answer": "Avec compute=... et @api.depends.",
    }
    return {**question, **changes}


SECTIONS = {("18.0", "developer/reference/backend/orm", "ORM API > Computed Fields")}


def test_valid_question_has_no_problem():
    assert check_questions([parse_question(make_question())], SECTIONS) == []


def test_missing_section_is_reported():
    ref = {"version": "18.0", "doc_id": "developer/reference/backend/orm", "section": "Inventée"}
    problems = check_questions([parse_question(make_question(references=[ref]))], SECTIONS)
    assert problems == ["R18-01 : section introuvable [18.0] developer/reference/backend/orm | Inventée"]


def test_inconsistent_fields_are_reported():
    questions = [
        parse_question(make_question(expected_tool="compare_versions")),
        parse_question(make_question(id="R19-01", version="19.0", lang="de")),
        parse_question(make_question(id="R19-01")),
    ]
    problems = check_questions(questions, SECTIONS)
    assert "R18-01 : l'outil attendu ne correspond pas au type « recherche »" in problems
    assert "R19-01 : langue inconnue « de »" in problems
    assert "R19-01 : référence en 18.0 pour une question en 19.0" in problems
    assert "R19-01 : identifiant en double" in problems


def test_comparison_question_accepts_references_from_both_versions():
    refs = [{"version": "18.0", "doc_id": "a", "section": "A"},
            {"version": "19.0", "doc_id": "a", "section": "A"}]
    question = parse_question(make_question(
        id="C-01", version="both", type="comparaison",
        expected_tool="compare_versions", references=refs,
    ))
    sections = {("18.0", "a", "A"), ("19.0", "a", "A")}
    assert check_questions([question], sections) == []


def test_load_questions_reports_the_faulty_line(tmp_path):
    path = tmp_path / "questions.jsonl"
    incomplete = {k: v for k, v in make_question().items() if k != "query_en"}
    path.write_text(json.dumps(make_question()) + "\n" + json.dumps(incomplete) + "\n",
                    encoding="utf-8")
    with pytest.raises(ValueError, match="ligne 2 : champs manquants : query_en"):
        load_questions(path)


def test_known_sections_reads_the_chunks(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROCESSED_DIR", tmp_path)
    chunk = {"doc_id": "developer/reference/views", "section_path": ["Views", "List view"]}
    (tmp_path / "chunks_18.0.jsonl").write_text(json.dumps(chunk) + "\n", encoding="utf-8")
    assert known_sections(["18.0"]) == {("18.0", "developer/reference/views", "Views > List view")}


# --- Métriques et évaluation de la recherche ----------------------------------

A, B, C = ("18.0", "p", "A"), ("18.0", "p", "B"), ("18.0", "p", "C")


def test_first_hit_rank_counts_from_one():
    assert first_hit_rank([A, B, C], {B, C}) == 2
    assert first_hit_rank([A, B], {C}) is None


def test_comparison_succeeds_only_when_every_version_is_found():
    assert combined_rank([1, 3]) == 3
    assert combined_rank([1, None]) is None


def test_summary_averages_recall_and_mrr():
    # Rangs 1, 2 et non trouvé : Recall@1 = 1/3, Recall@3 = 2/3, MRR = (1 + 1/2 + 0) / 3.
    scores = summarize([1, 2, None], (1, 3))
    assert scores["n"] == 3
    assert scores["recall@1"] == pytest.approx(1 / 3)
    assert scores["recall@3"] == pytest.approx(2 / 3)
    assert scores["mrr"] == pytest.approx(0.5)
    assert reciprocal_rank(None) == 0.0


class FakeSearcher:
    """Faux moteur : renvoie toujours les mêmes sections, dans l'ordre prévu."""

    def __init__(self, sections_by_version):
        self.sections = sections_by_version
        self.calls = []

    def search(self, query, version=None, k=5, mode="hybrid"):
        self.calls.append((query, version, mode))
        return [Document(page_content="", metadata={"version": version, "doc_id": "p", "section": s})
                for s in self.sections[version][:k]]


def test_rank_question_searches_each_version_of_a_comparison():
    refs = [{"version": "18.0", "doc_id": "p", "section": "B"},
            {"version": "19.0", "doc_id": "p", "section": "A"}]
    question = parse_question(make_question(id="C-01", version="both", type="comparaison",
                                            expected_tool="compare_versions", references=refs))
    searcher = FakeSearcher({"18.0": ["A", "B"], "19.0": ["A"]})
    assert rank_question(searcher, question, "query", "hybrid") == 2
    assert [call[1] for call in searcher.calls] == ["18.0", "19.0"]


def test_french_questions_are_also_measured_with_the_raw_question():
    ref = [{"version": "18.0", "doc_id": "p", "section": "B"}]
    question = parse_question(make_question(references=ref))
    rows = evaluate(FakeSearcher({"18.0": ["A", "B"]}), [question], modes=["bm25"])
    assert [(row["query"], row["rank"]) for row in rows] == [("anglaise", 2), ("brute", 2)]
    results, markdown = build_report(rows, [question], ["bm25"])
    assert results["global"][0]["mrr"] == pytest.approx(0.5)
    assert "# Évaluation de la recherche" in markdown


def test_markdown_table_rounds_numbers():
    assert markdown_table(["Mode", "MRR"], [["bm25", 0.12345]]) == "| Mode | MRR |\n|---|---|\n| bm25 | 0.123 |"
