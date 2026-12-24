"""Mesures sur les réponses de l'agent, puis rapport.

Pour chaque question : outils appelés, citations, temps de réponse et notes du
juge. Ces mesures sont ensuite moyennées, au total et par type de question.
"""
import re
from statistics import mean, median

from langchain_core.messages import AIMessage, ToolMessage

from odoo_assistant.benchmark.dataset import Question
from odoo_assistant.benchmark.report import markdown_table

TOOL_STEP = re.compile(r"^agir : (\w+) ->")                  # ex. "agir : search_docs -> 5 sources"
PAGE_URL = re.compile(r"/documentation/([^/]+)/(.+?)\.html")  # version et page dans l'URL


def tools_used(steps: list[str]) -> list[str]:
    """Outils réellement exécutés, dans l'ordre, lus dans le journal des étapes."""
    return [match.group(1) for step in steps if (match := TOOL_STEP.match(step))]


def tool_errors(messages: list) -> int:
    """Appels d'outils ratés : arguments mal formés par le modèle ou refusés par l'outil."""
    malformed = sum(len(m.invalid_tool_calls) for m in messages if isinstance(m, AIMessage))
    refused = sum(1 for m in messages
                  if isinstance(m, ToolMessage) and str(m.content).startswith("Error"))
    return malformed + refused


def citation_key(citation: dict) -> tuple[str, str, str] | None:
    """Section citée sous la forme (version, page, chemin), retrouvée à partir de l'URL.

    La version est lue dans l'URL : pour une comparaison, la source porte la
    mention "18.0 -> 19.0", mais l'URL désigne bien l'une des deux versions.
    """
    match = PAGE_URL.search(citation["url"])
    return (match.group(1), match.group(2), citation["section"]) if match else None


def make_record(question: Question, result: dict, seconds: float, failed_runs: int = 0) -> dict:
    """Ce qu'on garde d'une réponse de l'agent (c'est aussi ce qui est mis en cache).

    `failed_runs` compte les essais précédents rejetés par le fournisseur, par
    exemple parce que le modèle a mal écrit le nom d'un outil.
    """
    references = {ref.key for ref in question.references}
    tools = tools_used(result.get("steps", []))
    citations = result.get("citations", [])
    return {
        "id": question.id,
        "error": None,
        "answer": result.get("answer", ""),
        "tools": tools,
        "first_tool_ok": bool(tools) and tools[0] == question.expected_tool,
        "tool_called": question.expected_tool in tools,
        "tool_errors": tool_errors(result.get("messages", [])),
        "failed_runs": failed_runs,
        "citations": len(citations),
        "invalid_citations": len(result.get("invalid_citations", [])),
        "cites_reference": any(citation_key(c) in references for c in citations),
        "attempts": result.get("attempts", 0),
        "seconds": round(seconds, 2),
        "passages": [{k: p[k] for k in ("version", "section", "url", "text")}
                     for p in result.get("passages", [])],
    }


def failed_record(question: Question, error: Exception, failed_runs: int) -> dict:
    """Question restée sans réponse : elle compte comme un échec sur toutes les mesures."""
    return {
        "id": question.id, "error": str(error)[:500], "answer": "", "tools": [],
        "first_tool_ok": False, "tool_called": False, "tool_errors": 0,
        "failed_runs": failed_runs, "citations": 0, "invalid_citations": 0,
        "cites_reference": False, "attempts": 0, "seconds": None, "passages": [],
    }


def citations_valid(record: dict) -> bool:
    """Au moins une citation, et aucune qui renvoie à une source inexistante."""
    return record["citations"] > 0 and record["invalid_citations"] == 0


def share(values) -> float:
    """Proportion de vrais, de 0 à 1."""
    values = list(values)
    return float(mean(values)) if values else 0.0


def summarize_records(records: list[dict]) -> dict:
    """Moyennes d'un groupe de réponses ; les questions sans réponse comptent comme ratées.

    Les notes du juge ne portent que sur les réponses obtenues.
    """
    if not records:
        return {"n": 0}
    judged = [r["judge"] for r in records if r.get("judge")]
    seconds = [r["seconds"] for r in records if r["seconds"] is not None]
    return {
        "n": len(records),
        "no_answer": share(bool(r.get("error")) for r in records),
        "first_tool_ok": share(r["first_tool_ok"] for r in records),
        "tool_called": share(r["tool_called"] for r in records),
        "with_tool_errors": share(r["tool_errors"] + r.get("failed_runs", 0) > 0 for r in records),
        "citations_valid": share(citations_valid(r) for r in records),
        "cites_reference": share(r["cites_reference"] for r in records),
        "judged": len(judged),
        "faithfulness": float(mean(j["faithfulness"] for j in judged)) if judged else None,
        "correctness": float(mean(j["correctness"] for j in judged)) if judged else None,
        "seconds_median": float(median(seconds)) if seconds else None,
        "seconds_max": max(seconds) if seconds else None,
    }


SUMMARY_COLUMNS = [
    ("n", "n"), ("no_answer", "Sans réponse"), ("first_tool_ok", "1er outil correct"),
    ("tool_called", "Outil attendu appelé"),
    ("with_tool_errors", "Appels ratés"), ("citations_valid", "Citations valides"),
    ("cites_reference", "Cite une référence"), ("faithfulness", "Fidélité /5"),
    ("correctness", "Justesse /5"), ("seconds_median", "Temps médian (s)"),
]


def summary_table(summaries: dict[str, dict]) -> str:
    headers = ["Groupe"] + [label for _, label in SUMMARY_COLUMNS]
    rows = [[name] + [s.get(key) if s.get(key) is not None else "-" for key, _ in SUMMARY_COLUMNS]
            for name, s in summaries.items()]
    return markdown_table(headers, rows)


def build_report(records: list[dict], questions: list[Question], model: str,
                 judge_model: str, run_date: str) -> tuple[dict, str]:
    """Résultats complets (JSON) et rapport lisible (Markdown)."""
    by_id = {q.id: q for q in questions}
    summaries = {"Total": summarize_records(records)}
    for kind in sorted({by_id[r["id"]].type for r in records}):
        summaries[kind] = summarize_records([r for r in records if by_id[r["id"]].type == kind])

    results = {"date": run_date, "model": model, "judge_model": judge_model,
               "summary": summaries, "per_question": records}

    detail_rows = []
    for r in records:
        j = r.get("judge") or {}
        tools = "échec : sans réponse" if r.get("error") else ", ".join(r["tools"]) or "-"
        detail_rows.append([
            r["id"], tools, r.get("failed_runs", 0), "oui" if r["first_tool_ok"] else "non",
            "oui" if citations_valid(r) else "non", "oui" if r["cites_reference"] else "non",
            j.get("faithfulness", "-"), j.get("correctness", "-"), r["seconds"] or "-",
        ])
    same_judge = judge_model == model
    markdown = "\n\n".join([
        "# Évaluation des réponses de l'agent",
        f"Date : {run_date}. Modèle qui répond : `{model}`. Juge : `{judge_model}`. "
        f"{len(records)} questions évaluées.",
        ("Attention : le juge est le même modèle que celui qui répond, ce qui peut "
         "rendre les notes plus indulgentes." if same_judge else
         "Le juge est un modèle différent de celui qui répond."),
        "## Résultats", summary_table(summaries),
        "Les proportions vont de 0 à 1. « Sans réponse » : part des questions restées sans "
        "réponse après les nouveaux essais ; elles comptent comme ratées dans les autres "
        "colonnes, sauf les notes du juge, calculées sur les réponses obtenues. « Appels "
        "ratés » : part des questions avec au moins un appel d'outil mal formé, refusé par "
        "l'outil ou rejeté par le fournisseur.",
        "## Détail par question",
        markdown_table(["Question", "Outils appelés", "Essais rejetés", "1er outil correct",
                        "Citations valides", "Cite une référence", "Fidélité", "Justesse",
                        "Temps (s)"], detail_rows),
    ]) + "\n"
    return results, markdown
