"""Expérience : regrouper les résultats de recherche par section.

    python -m odoo_assistant.benchmark.sections

Une section longue est découpée en plusieurs morceaux (chunks). Plusieurs
morceaux d'une même section peuvent donc occuper plusieurs places du top k,
au détriment d'autres sections. Ici, on ne garde que le premier morceau de
chaque section, puis on mesure Recall@k et MRR avant et après.

La recherche du projet n'est pas modifiée : le regroupement est appliqué
par-dessus, le temps de l'expérience.

Résultats : reports/benchmark/sections.json et reports/benchmark/sections.md
"""
from datetime import date

from odoo_assistant.benchmark import settings
from odoo_assistant.benchmark.dataset import load_questions
from odoo_assistant.benchmark.report import markdown_table, save
from odoo_assistant.benchmark.retrieval import QUERY_EN, evaluate, result_key, summary_rows
from odoo_assistant.rag.search import MODES, HybridSearcher

POOL = 40  # résultats demandés avant regroupement, pour avoir assez de sections distinctes
TOP = 5    # taille du top k donné à l'agent (config.TOP_K)


class GroupedSearcher:
    """Même interface que HybridSearcher, mais une seule place par section."""

    def __init__(self, searcher, pool: int = POOL):
        self.searcher = searcher
        self.pool = pool

    def search(self, query, version=None, k=TOP, mode="hybrid"):
        seen, kept = set(), []
        for doc in self.searcher.search(query, version=version, k=max(k, self.pool), mode=mode):
            key = result_key(doc)
            if key not in seen:
                seen.add(key)
                kept.append(doc)
        return kept[:k]


def distinct_sections(searcher, questions, mode: str, k: int = TOP) -> float:
    """Nombre moyen de sections différentes dans le top k (requête anglaise)."""
    counts = []
    for question in questions:
        for version in sorted({ref.version for ref in question.references}):
            results = searcher.search(question.query_en, version=version, k=k, mode=mode)
            counts.append(len({result_key(doc) for doc in results}))
    return sum(counts) / len(counts) if counts else 0.0


def compare(searcher, questions, modes=MODES) -> list[dict]:
    """Une ligne par (mode, variante) : métriques et diversité du top k."""
    variants = {"sans regroupement": searcher, "par section": GroupedSearcher(searcher)}
    lines = []
    for name, variant in variants.items():
        rows = [r for r in evaluate(variant, questions, modes) if r["query"] == QUERY_EN]
        for summary in summary_rows(rows, None, modes):
            lines.append({"variant": name, "mode": summary["mode"],
                          "distinct_top5": distinct_sections(variant, questions, summary["mode"]),
                          **{k: v for k, v in summary.items() if k not in ("group", "mode")}})
    return lines


def build_report(lines: list[dict], n_questions: int) -> tuple[dict, str]:
    metrics = [f"recall@{k}" for k in settings.KS] + ["mrr"]
    headers = ["Mode", "Variante", f"Sections distinctes (top {TOP})"]
    headers += [f"Recall@{k}" for k in settings.KS] + ["MRR"]
    ordered = sorted(lines, key=lambda line: (line["mode"], line["variant"] != "sans regroupement"))
    rows = [[line["mode"], line["variant"], line["distinct_top5"]] + [line[m] for m in metrics]
            for line in ordered]
    results = {"date": date.today().isoformat(), "questions": n_questions,
               "pool": POOL, "results": lines}
    markdown = "\n\n".join([
        "# Expérience : regroupement des résultats par section",
        f"Date : {results['date']}. {n_questions} questions, requête anglaise (`query_en`). "
        f"Variante « par section » : on demande {POOL} résultats, on ne garde que le premier "
        "morceau de chaque section, puis on coupe au top k. La recherche du projet n'est pas "
        "modifiée.",
        markdown_table(headers, rows),
        "Une bonne réponse étant comptée au niveau de la section, le regroupement ne peut "
        "qu'avancer la première bonne section : l'écart mesure la place perdue par les "
        "morceaux en double.",
    ]) + "\n"
    return results, markdown


def main() -> None:
    questions = load_questions()
    print(f"{len(questions)} questions, modes : {', '.join(MODES)}")
    lines = compare(HybridSearcher(), questions)
    results, markdown = build_report(lines, len(questions))
    json_path, md_path = save("sections", results, markdown)
    print(f"\n{markdown}")
    print(f"Rapport : {md_path}\nDétail  : {json_path}")


if __name__ == "__main__":
    main()
