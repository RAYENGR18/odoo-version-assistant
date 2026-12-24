import asyncio
import json

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage

from odoo_assistant import config
from odoo_assistant.benchmark.dataset import (
    check_questions, known_sections, load_questions, parse_question,
)
from odoo_assistant.benchmark.metrics import (
    combined_rank, first_hit_rank, reciprocal_rank, summarize,
)
from odoo_assistant.benchmark.generation import (
    collect_answers, is_rate_limit, load_cache, with_retries,
)
from odoo_assistant.benchmark.judge import parse_verdict
from odoo_assistant.benchmark.report import markdown_table
from odoo_assistant.benchmark.retrieval import build_report, evaluate, rank_question
from odoo_assistant.benchmark.scoring import build_report as build_generation_report
from odoo_assistant.benchmark.scoring import citation_key, make_record, summarize_records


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


# --- Évaluation des réponses de l'agent ---------------------------------------

class RateLimitError(Exception):
    status_code = 429


def agent_result(steps, citations, invalid=(), messages=()):
    """Résultat d'agent minimal, de la même forme que celui du vrai graphe."""
    return {"answer": "Réponse [1].", "steps": steps, "citations": citations,
            "invalid_citations": list(invalid), "messages": list(messages),
            "attempts": 1, "passages": [{"version": "18.0", "section": "S", "url": "u", "text": "t"}]}


ORM_URL = "https://www.odoo.com/documentation/18.0/developer/reference/backend/orm.html#computed-fields"


def test_record_checks_tool_and_cited_reference():
    question = parse_question(make_question())
    citation = {"number": 1, "version": "18.0", "section": "ORM API > Computed Fields", "url": ORM_URL}
    bad_call = AIMessage(content="", invalid_tool_calls=[
        {"name": "search_docs", "args": "{oops", "id": "1", "error": "JSON invalide"}])
    result = agent_result(["comprendre : ...", "agir : search_docs -> 5 sources",
                           "agir : find_troubleshooting -> 2 sources"], [citation],
                          messages=[bad_call])
    record = make_record(question, result, 3.14159)
    assert record["tools"] == ["search_docs", "find_troubleshooting"]
    assert record["first_tool_ok"] and record["tool_called"]
    assert record["tool_errors"] == 1
    assert record["cites_reference"] and record["seconds"] == 3.14


def test_citation_version_is_read_from_the_url():
    # Pour une comparaison, la source porte "18.0 -> 19.0" ; l'URL donne la vraie version.
    citation = {"version": "18.0 -> 19.0", "section": "External JSON-2 API",
                "url": "https://www.odoo.com/documentation/19.0/developer/reference/external_api.html"}
    assert citation_key(citation) == ("19.0", "developer/reference/external_api", "External JSON-2 API")


def test_parse_verdict_ignores_reasoning_and_checks_the_grid():
    text = '<think>hmm {not json}</think>\n{"faithfulness": 5, "faithfulness_reason": "ok", ' \
           '"correctness": 4, "correctness_reason": "un détail manque"}'
    verdict = parse_verdict(text)
    assert verdict["faithfulness"] == 5 and verdict["correctness"] == 4
    with pytest.raises(ValueError):
        parse_verdict('{"faithfulness": 9, "correctness": 1}')
    with pytest.raises(ValueError):
        parse_verdict("pas de JSON")


def test_rate_limit_is_found_inside_an_exception_group():
    assert is_rate_limit(ExceptionGroup("tâches", [ValueError("x"), RateLimitError("trop")]))
    assert not is_rate_limit(ValueError("autre erreur"))


def test_retries_wait_longer_after_each_rate_limit():
    calls, waits = [], []

    async def call():
        calls.append(1)
        if len(calls) < 3:
            raise RateLimitError("429")
        return "ok"

    async def fake_sleep(seconds):
        waits.append(seconds)

    assert asyncio.run(with_retries(call, waits=(10, 20, 40), sleep=fake_sleep)) == "ok"
    assert waits == [10, 20]


def test_answers_already_in_cache_are_not_asked_again(tmp_path):
    question = parse_question(make_question())
    asked = []

    async def ask(text):
        asked.append(text)
        return agent_result(["agir : search_docs -> 1 sources"], []), 1.0

    async def reset():
        pass

    path = tmp_path / "cache.jsonl"
    for _ in range(2):  # deuxième passage : tout vient du cache
        records = load_cache(path)
        asyncio.run(collect_answers([question], records, path, ask, reset, pause=0))
    assert asked == ["Comment définir un champ calculé ?"]
    assert load_cache(path)["R18-01"]["first_tool_ok"] is True


def test_generation_report_names_the_models():
    question = parse_question(make_question())
    record = make_record(question, agent_result(["agir : search_docs -> 1 sources"], []), 2.0)
    record["judge"] = {"faithfulness": 4, "correctness": 3, "model": "m"}
    results, markdown = build_generation_report([record], [question], "groq:m", "groq:m", "2026-12-18")
    assert results["summary"]["Total"]["faithfulness"] == 4
    assert results["summary"]["recherche"]["first_tool_ok"] == 1
    assert "`groq:m`" in markdown and "même modèle" in markdown


class RejectedToolCall(Exception):
    """Erreur renvoyée par le fournisseur quand le modèle écrit mal un appel d'outil."""


def run_collect(tmp_path, ask, retry_failed=False, records=None):
    async def reset():
        pass
    path = tmp_path / "cache.jsonl"
    records = load_cache(path) if records is None else records
    question = parse_question(make_question())
    asyncio.run(collect_answers([question], records, path, ask, reset, pause=0,
                                retry_failed=retry_failed))
    return load_cache(path)["R18-01"]


def test_rejected_tool_call_is_retried_and_counted(tmp_path):
    calls = []

    async def ask(text):
        calls.append(text)
        if len(calls) == 1:
            raise RejectedToolCall("Error code: 400 - tool_use_failed: 'searchdocs'")
        return agent_result(["agir : search_docs -> 1 sources"], []), 1.0

    record = run_collect(tmp_path, ask)
    assert len(calls) == 2
    assert record["error"] is None and record["failed_runs"] == 1


def test_question_without_answer_counts_as_a_failure(tmp_path):
    async def always_rejected(text):
        raise RejectedToolCall("tool_use_failed")

    record = run_collect(tmp_path, always_rejected)
    assert record["error"] and record["failed_runs"] == 3  # 1 essai + 2 nouveaux essais
    summary = summarize_records([record])
    assert summary["no_answer"] == 1.0 and summary["first_tool_ok"] == 0.0

    async def works(text):
        return agent_result(["agir : search_docs -> 1 sources"], []), 1.0

    retried = run_collect(tmp_path, works, retry_failed=True)
    assert retried["error"] is None
