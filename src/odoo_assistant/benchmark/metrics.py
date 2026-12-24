"""Métriques de recherche : rang de la première bonne section, Recall@k et MRR.

Un résultat est bon si sa section (version, page, chemin) fait partie des
références de la question : n'importe quel chunk de la section compte.

Pour une question de comparaison, les références couvrent parfois les deux
versions. On cherche alors dans chaque version séparément et la question n'est
réussie au rang r que si chaque version a trouvé une de ses références avant r.
"""
from statistics import mean

Key = tuple[str, str, str]  # (version, page, chemin de section)


def first_hit_rank(results: list[Key], references: set[Key]) -> int | None:
    """Rang (à partir de 1) du premier résultat qui est une référence, sinon None."""
    for rank, key in enumerate(results, start=1):
        if key in references:
            return rank
    return None


def combined_rank(ranks: list[int | None]) -> int | None:
    """Rang auquel toutes les versions ont trouvé une référence (le plus mauvais rang)."""
    if not ranks or any(rank is None for rank in ranks):
        return None
    return max(ranks)


def recall_at(rank: int | None, k: int) -> float:
    """1 si une bonne section est dans les k premiers résultats, sinon 0."""
    return 1.0 if rank is not None and rank <= k else 0.0


def reciprocal_rank(rank: int | None) -> float:
    """1/rang de la première bonne section ; 0 si elle n'a pas été trouvée."""
    return 1.0 / rank if rank else 0.0


def summarize(ranks: list[int | None], ks: tuple[int, ...]) -> dict:
    """Moyennes sur un groupe de questions : Recall@k pour chaque k, puis MRR."""
    if not ranks:
        return {"n": 0, **{f"recall@{k}": 0.0 for k in ks}, "mrr": 0.0}
    scores = {f"recall@{k}": mean(recall_at(r, k) for r in ranks) for k in ks}
    return {"n": len(ranks), **scores, "mrr": mean(reciprocal_rank(r) for r in ranks)}
