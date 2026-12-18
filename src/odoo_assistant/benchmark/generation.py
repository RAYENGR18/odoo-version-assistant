"""Évaluation des réponses de l'agent : outils, citations, notes du juge, temps.

    python -m odoo_assistant.benchmark.generation --limit 3   # essai sur 3 questions
    python -m odoo_assistant.benchmark.generation             # toutes les questions

Chaque question est posée à l'agent complet (graphe LangGraph + outils MCP),
telle qu'un utilisateur l'écrirait : l'agent déduit lui-même la version visée.

Chaque réponse est enregistrée dans reports/benchmark/cache/ dès qu'elle est
obtenue. Une relance ne repose que les questions manquantes : rien n'est payé
deux fois, et une interruption ne fait rien perdre. Les limites de requêtes du
fournisseur (erreur 429) sont gérées par une pause entre les questions et par
de nouvelles tentatives espacées.

Résultats : reports/benchmark/generation.json et reports/benchmark/generation.md
"""
import argparse
import asyncio
import json
import re
import time
from datetime import date
from pathlib import Path

from odoo_assistant import config
from odoo_assistant.agent.graph import Assistant
from odoo_assistant.benchmark import settings
from odoo_assistant.benchmark.dataset import load_questions
from odoo_assistant.benchmark.judge import judge_answer, make_judge
from odoo_assistant.benchmark.report import save
from odoo_assistant.benchmark.scoring import (
    build_report, failed_record, make_record, summary_table,
)
from odoo_assistant.rag.llm import get_llm


def cache_path(model: str) -> Path:
    """Un fichier de cache par modèle : changer de modèle ne mélange pas les réponses."""
    slug = re.sub(r"[^a-z0-9]+", "-", model.lower()).strip("-")
    return settings.CACHE_DIR / f"generation_{slug}.jsonl"


def load_cache(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {r["id"]: r for r in map(json.loads, f) if r}


def save_cache(path: Path, records: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(r, ensure_ascii=False) for r in records.values()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def any_error(error: BaseException, test) -> bool:
    """Vrai si `test` reconnaît l'erreur, ou l'une des erreurs qu'elle enveloppe."""
    if test(error):
        return True
    inner = list(getattr(error, "exceptions", []))  # groupe d'exceptions (tâches parallèles)
    if error.__cause__:
        inner.append(error.__cause__)
    return any(any_error(e, test) for e in inner)


def is_rate_limit(error: BaseException) -> bool:
    """Erreur 429 : trop de requêtes en peu de temps."""
    def test(e):
        text = str(e).lower()
        return getattr(e, "status_code", None) == 429 or "429" in text or "rate limit" in text
    return any_error(error, test)


def is_rejected_tool_call(error: BaseException) -> bool:
    """Le fournisseur a refusé un appel d'outil mal formé (ex. nom d'outil mal écrit)."""
    return any_error(error, lambda e: "tool_use_failed" in str(e))


async def with_retries(call, on_retry=None, waits=settings.RETRY_WAITS, sleep=asyncio.sleep):
    """Lance `call()` ; après une erreur 429, attend puis réessaie, de plus en plus tard."""
    for attempt in range(len(waits) + 1):
        try:
            return await call()
        except Exception as error:
            if attempt == len(waits) or not is_rate_limit(error):
                raise
            print(f"   limite de requêtes atteinte, nouvelle tentative dans {waits[attempt]} s")
            if on_retry:
                await on_retry()
            await sleep(waits[attempt])


class AgentRunner:
    """Garde l'agent ouvert d'une question à l'autre ; le rouvre après une erreur."""

    def __init__(self, llm):
        self.llm = llm
        self.assistant: Assistant | None = None

    async def ask(self, question: str) -> tuple[dict, float]:
        if self.assistant is None:
            self.assistant = await Assistant(llm=self.llm).__aenter__()
        start = time.perf_counter()
        result = await self.assistant.ask(question)
        return result, time.perf_counter() - start

    async def close(self) -> None:
        if self.assistant is not None:
            try:
                await self.assistant.__aexit__(None, None, None)
            except Exception:  # la connexion est peut-être déjà rompue
                pass
            self.assistant = None


async def answer_one(question, ask, reset) -> dict:
    """Pose une question ; un appel d'outil rejeté est retenté, et compté.

    Si la question reste sans réponse, elle est enregistrée comme un échec :
    elle compte dans les résultats au lieu d'en disparaître.
    """
    rejected = 0
    while True:
        try:
            result, seconds = await with_retries(lambda: ask(question.question), on_retry=reset)
            return make_record(question, result, seconds, failed_runs=rejected)
        except Exception as error:
            await reset()  # la connexion aux outils peut être rompue : on la rouvre
            if is_rejected_tool_call(error):
                rejected += 1
                if rejected <= settings.TOOL_RETRIES:
                    print(f"   {question.id} : appel d'outil rejeté, nouvel essai")
                    continue
            return failed_record(question, error, rejected)


async def collect_answers(questions, records, path, ask, reset, pause=settings.PAUSE_SECONDS,
                          retry_failed=False):
    """Pose les questions qui n'ont pas encore de réponse en cache."""
    missing = [q for q in questions if q.id not in records
               or (retry_failed and records[q.id].get("error"))]
    for number, question in enumerate(missing, start=1):
        record = await answer_one(question, ask, reset)
        records[question.id] = record
        save_cache(path, records)
        if record["error"]:
            print(f"[{number}/{len(missing)}] {question.id} : sans réponse ({record['error'][:150]})")
        else:
            print(f"[{number}/{len(missing)}] {question.id} : {record['seconds']:.1f} s, "
                  f"outils {record['tools']}")
        await asyncio.sleep(pause)


async def collect_verdicts(questions, records, path, llm, pause=settings.PAUSE_SECONDS):
    """Fait noter les réponses qui n'ont pas encore de note de ce juge."""
    for question in questions:
        record = records.get(question.id)
        if (record is None or record.get("error")
                or (record.get("judge") or {}).get("model") == settings.JUDGE_MODEL):
            continue
        try:
            record["judge"] = await with_retries(lambda: judge_answer(
                llm, question.question, question.reference_answer,
                record["passages"], record["answer"]))
        except Exception as error:
            print(f"   {question.id} : note impossible ({error})")
            continue
        save_cache(path, records)
        print(f"   {question.id} : fidélité {record['judge']['faithfulness']}/5, "
              f"justesse {record['judge']['correctness']}/5")
        await asyncio.sleep(pause)


async def main() -> None:
    parser = argparse.ArgumentParser(description="Évaluation des réponses de l'agent")
    parser.add_argument("--limit", type=int, help="ne traiter que les N premières questions")
    parser.add_argument("--retry-failed", action="store_true",
                        help="reposer les questions restées sans réponse")
    args = parser.parse_args()

    questions = load_questions()[:args.limit]
    model = f"{config.LLM_PROVIDER}:{config.LLM_MODEL}"
    judge_model = f"{config.LLM_PROVIDER}:{settings.JUDGE_MODEL}"
    path = cache_path(config.LLM_MODEL)
    records = load_cache(path)
    print(f"{len(questions)} questions, modèle {model}, juge {judge_model}")
    print(f"Déjà en cache : {sum(q.id in records for q in questions)}")

    runner = AgentRunner(get_llm())
    try:
        await collect_answers(questions, records, path, runner.ask, runner.close,
                              retry_failed=args.retry_failed)
    finally:
        await runner.close()
    print("\nNotation par le juge :")
    await collect_verdicts(questions, records, path, make_judge())

    done = [{k: v for k, v in records[q.id].items() if k != "passages"}
            for q in questions if q.id in records]
    results, markdown = build_report(done, questions, model, judge_model, date.today().isoformat())
    json_path, md_path = save("generation", results, markdown)
    print(f"\n{summary_table(results['summary'])}\n")
    print(f"Rapport : {md_path}\nDétail  : {json_path}")


if __name__ == "__main__":
    asyncio.run(main())
