"""Évaluation de la recherche : Recall@k et MRR, sans appel au modèle de langage.

    python -m odoo_assistant.benchmark.retrieval

Chaque question est cherchée avec chacun des trois modes (dense, bm25, hybrid).
La requête utilisée est la version anglaise stockée dans le jeu (query_en), ce
qui mesure la recherche seule, sans dépendre de l'étape de reformulation.
Pour les questions en français, on mesure aussi la question brute : l'écart
montre ce qu'apporte la reformulation en anglais.

Résultats : reports/benchmark/retrieval.json et reports/benchmark/retrieval.md
"""
import argparse
from collections import defaultdict
from datetime import date

from odoo_assistant.benchmark import settings
from odoo_assistant.benchmark.dataset import Question, load_questions
from odoo_assistant.benchmark.metrics import Key, combined_rank, first_hit_rank, summarize
from odoo_assistant.benchmark.report import markdown_table, save
from odoo_assistant.rag.search import MODES, HybridSearcher

QUERY_EN = "anglaise"    # requête anglaise du jeu
QUERY_RAW = "brute"      # question telle qu'écrite par l'utilisateur


def result_key(doc) -> Key:
    """Section d'un résultat de recherche : (version, page, chemin)."""
    meta = doc.metadata
    return (meta["version"], meta["doc_id"], meta["section"])


def rank_question(searcher, question: Question, query: str, mode: str,
                  depth: int = max(settings.KS)) -> int | None:
    """Rang de la première bonne section pour une question, ou None.

    Une question sur une seule version est cherchée dans cette version. Une
    question de comparaison est cherchée dans chaque version qui a des références.
    """
    by_version: dict[str, set[Key]] = defaultdict(set)
    for ref in question.references:
        by_version[ref.version].add(ref.key)

    ranks = []
    for version, references in sorted(by_version.items()):
        results = searcher.search(query, version=version, k=depth, mode=mode)
        ranks.append(first_hit_rank([result_key(doc) for doc in results], references))
    return combined_rank(ranks)


def evaluate(searcher, questions: list[Question], modes=MODES) -> list[dict]:
    """Une ligne par (question, mode, requête), avec le rang obtenu."""
    rows = []
    for question in questions:
        queries = {QUERY_EN: question.query_en}
        if question.lang == "fr":
            queries[QUERY_RAW] = question.question
        for mode in modes:
            for variant, query in queries.items():
                rows.append({
                    "id": question.id, "type": question.type, "lang": question.lang,
                    "version": question.version, "mode": mode, "query": variant,
                    "rank": rank_question(searcher, question, query, mode),
                })
    return rows


def summary_rows(rows: list[dict], group_by: str | None, modes) -> list[dict]:
    """Métriques par mode, éventuellement par groupe (version, type ou langue)."""
    groups = sorted({row[group_by] for row in rows}) if group_by else [None]
    summaries = []
    for group in groups:
        for mode in modes:
            ranks = [row["rank"] for row in rows if row["mode"] == mode
                     and (group is None or row[group_by] == group)]
            summaries.append({"group": group, "mode": mode, **summarize(ranks, settings.KS)})
    return summaries


def as_table(summaries: list[dict], first_column: str | None = None) -> str:
    metrics = [f"recall@{k}" for k in settings.KS] + ["mrr"]
    headers = ([first_column] if first_column else []) + ["Mode", "n"]
    headers += [f"Recall@{k}" for k in settings.KS] + ["MRR"]
    rows = [([s["group"]] if first_column else []) + [s["mode"], s["n"]] + [s[m] for m in metrics]
            for s in summaries]
    return markdown_table(headers, rows)


def build_report(rows: list[dict], questions: list[Question], modes) -> tuple[dict, str]:
    """Assemble les résultats complets (JSON) et le rapport lisible (Markdown)."""
    english = [row for row in rows if row["query"] == QUERY_EN]
    french = [row for row in rows if row["lang"] == "fr"]
    results = {
        "date": date.today().isoformat(),
        "questions": len(questions),
        "ks": list(settings.KS),
        "global": summary_rows(english, None, modes),
        "by_version": summary_rows(english, "version", modes),
        "by_type": summary_rows(english, "type", modes),
        "french_queries": summary_rows(french, "query", modes),
        "per_question": rows,
    }

    best_mode = max(results["global"], key=lambda s: s["mrr"])["mode"]
    texts = {q.id: q.question for q in questions}
    missed = [row for row in english if row["mode"] == best_mode and row["rank"] is None]

    markdown = "\n\n".join([
        "# Évaluation de la recherche",
        f"Date : {results['date']}. {len(questions)} questions. Une réponse est correcte "
        "si l'un des résultats appartient à une section de référence. "
        "Requête : version anglaise de la question (`query_en`).",
        "## Résultats globaux", as_table(results["global"]),
        "## Par version visée", as_table(results["by_version"], "Version"),
        "## Par type de question", as_table(results["by_type"], "Type"),
        "## Questions en français : requête anglaise ou question brute",
        "Le modèle d'embedding et la documentation sont en anglais. Ce tableau compare, "
        "sur les questions françaises, la requête anglaise à la question telle qu'écrite.",
        as_table(results["french_queries"], "Requête"),
        f"## Questions sans bonne section dans le top {max(settings.KS)} (mode {best_mode})",
        "\n".join(f"- {row['id']} : {texts[row['id']]}" for row in missed) or "Aucune.",
    ]) + "\n"
    return results, markdown


def main() -> None:
    parser = argparse.ArgumentParser(description="Évaluation de la recherche (Recall@k, MRR)")
    parser.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES))
    args = parser.parse_args()

    questions = load_questions()
    print(f"{len(questions)} questions, modes : {', '.join(args.modes)}")
    rows = evaluate(HybridSearcher(), questions, args.modes)
    results, markdown = build_report(rows, questions, args.modes)
    json_path, md_path = save("retrieval", results, markdown)

    print(f"\n{as_table(results['global'])}\n")
    print(f"Rapport : {md_path}\nDétail  : {json_path}")


if __name__ == "__main__":
    main()
