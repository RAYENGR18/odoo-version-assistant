"""Tests du benchmark : quota du fournisseur et mesure du temps de réponse."""
import asyncio

import pytest
from langchain_core.messages import AIMessage

from odoo_assistant import config
from odoo_assistant.benchmark import judge, settings
from odoo_assistant.benchmark.dataset import parse_question
from odoo_assistant.benchmark.generation import (
    QuotaExhausted, collect_answers, collect_verdicts, for_report, is_quota_failure, load_cache,
    with_retries,
)

DAILY = "Error code: 429 - Rate limit reached on requests per day (RPD). Please try again in 14m24s."
MINUTE = "Error code: 429 - Rate limit reached on tokens per minute (TPM)."


class RateLimitError(Exception):
    status_code = 429


def make_question(qid):
    return parse_question({
        "id": qid, "question": f"Question {qid} ?", "query_en": "q", "lang": "fr",
        "version": "18.0", "type": "recherche", "expected_tool": "search_docs",
        "references": [{"version": "18.0", "doc_id": "d", "section": "S"}],
        "reference_answer": "r",
    })


def agent_result():
    return {"steps": ["agir : search_docs -> 1 sources"], "messages": [AIMessage(content="ok")],
            "answer": "ok", "citations": [], "invalid_citations": [], "passages": [],
            "attempts": 1}


async def no_wait(seconds):
    raise AssertionError("aucune attente attendue")


def test_daily_limit_stops_at_once_without_waiting():
    async def call():
        raise RateLimitError(DAILY)

    with pytest.raises(QuotaExhausted):
        asyncio.run(with_retries(call, sleep=no_wait))


def test_minute_limit_still_waits_then_gives_up():
    waits = []

    async def call():
        raise RateLimitError(MINUTE)

    async def fake_sleep(seconds):
        waits.append(seconds)

    with pytest.raises(QuotaExhausted):
        asyncio.run(with_retries(call, waits=(10, 20), sleep=fake_sleep))
    assert waits == [10, 20]


def test_quota_stops_the_run_and_leaves_questions_to_ask(tmp_path):
    asked = []

    async def ask(text):
        asked.append(text)
        if len(asked) > 1:
            raise RateLimitError(DAILY)
        return agent_result(), 1.0

    async def reset():
        pass

    path = tmp_path / "cache.jsonl"
    questions = [make_question(q) for q in ("R18-01", "R18-02", "R18-03")]
    finished = asyncio.run(collect_answers(questions, {}, path, ask, reset, pause=0))
    assert finished is False
    assert len(asked) == 2                         # R18-03 n'est pas posée pour rien
    assert list(load_cache(path)) == ["R18-01"]    # R18-02 n'est pas comptée comme un échec


def test_old_quota_failures_are_asked_again():
    assert is_quota_failure({"error": f"{DAILY}"})
    assert not is_quota_failure({"error": "tool_use_failed"})
    assert not is_quota_failure({"error": None})


def test_judge_quota_stops_the_grading(tmp_path, monkeypatch):
    graded = []

    async def judge_answer(llm, *args):
        graded.append(1)
        raise RateLimitError(DAILY)

    monkeypatch.setattr("odoo_assistant.benchmark.generation.judge_answer", judge_answer)
    questions = [make_question(q) for q in ("R18-01", "R18-02")]
    records = {q.id: {"id": q.id, "error": None, "answer": "ok", "passages": []} for q in questions}
    asyncio.run(collect_verdicts(questions, records, tmp_path / "c.jsonl", llm=None, pause=0))
    assert len(graded) == 1 and "judge" not in records["R18-01"]


def test_benchmark_models_do_not_retry_on_their_own(monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    monkeypatch.setattr(settings, "JUDGE_MODEL", "un-modele")
    llm = judge.make_judge()
    assert llm.max_retries == 0 and llm.model_name == "un-modele"


def test_report_ignores_notes_from_another_judge(monkeypatch):
    monkeypatch.setattr(settings, "JUDGE_MODEL", "nouveau-juge")
    old = {"id": "R18-01", "passages": [], "judge": {"model": "ancien-juge", "correctness": 5}}
    new = {"id": "R18-02", "passages": [], "judge": {"model": "nouveau-juge", "correctness": 4}}
    assert "judge" not in for_report(old) and "passages" not in for_report(old)
    assert for_report(new)["judge"]["correctness"] == 4


def test_unknown_judge_model_stops_the_grading_at_once(tmp_path, monkeypatch):
    graded = []

    async def judge_answer(llm, *args):
        graded.append(1)
        raise Exception("Error code: 404 - model_not_found")

    monkeypatch.setattr("odoo_assistant.benchmark.generation.judge_answer", judge_answer)
    questions = [make_question(q) for q in ("R18-01", "R18-02")]
    records = {q.id: {"id": q.id, "error": None, "answer": "ok", "passages": []} for q in questions}
    asyncio.run(collect_verdicts(questions, records, tmp_path / "c.jsonl", llm=None, pause=0))
    assert len(graded) == 1
