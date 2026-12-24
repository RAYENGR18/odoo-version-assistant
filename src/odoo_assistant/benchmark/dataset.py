"""Jeu d'évaluation : chargement et vérification des questions.

    python -m odoo_assistant.benchmark.dataset

Chaque ligne de data/eval/questions.jsonl est une question, avec la ou les
sections de la doc qui y répondent (les références). Une section est repérée
par (version, page, chemin de section) et non par un identifiant de chunk :
les identifiants changent si on change le découpage, les sections non.

La vérification contrôle le format de chaque question et que chaque référence
existe vraiment dans les chunks produits par l'ingestion.
"""
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from odoo_assistant import config
from odoo_assistant.benchmark import settings

REQUIRED_KEYS = (
    "id", "question", "query_en", "lang", "version", "type",
    "expected_tool", "references", "reference_answer",
)


@dataclass(frozen=True)
class Reference:
    """Une section de la doc qui répond à la question."""
    version: str
    doc_id: str    # page, ex. "developer/reference/backend/orm"
    section: str   # chemin de section, ex. "ORM API > Fields > Computed Fields"

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.version, self.doc_id, self.section)


@dataclass
class Question:
    id: str
    question: str          # telle qu'un utilisateur la poserait
    query_en: str          # requête anglaise équivalente, pour la recherche seule
    lang: str              # "fr" ou "en"
    version: str           # "18.0", "19.0" ou "both"
    type: str              # "recherche", "comparaison" ou "depannage"
    expected_tool: str
    references: list[Reference]
    reference_answer: str  # réponse courte attendue, utilisée par le juge


def parse_question(data: dict) -> Question:
    """Transforme une ligne JSON en Question ; refuse une ligne incomplète."""
    missing = [key for key in REQUIRED_KEYS if key not in data]
    if missing:
        raise ValueError(f"champs manquants : {', '.join(missing)}")
    references = [Reference(r["version"], r["doc_id"], r["section"]) for r in data["references"]]
    return Question(**{**{key: data[key] for key in REQUIRED_KEYS}, "references": references})


def load_questions(path: Path = settings.QUESTIONS_PATH) -> list[Question]:
    """Lit le jeu d'évaluation ; une erreur indique le numéro de ligne fautif."""
    questions = []
    with path.open(encoding="utf-8") as f:
        for number, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                questions.append(parse_question(json.loads(line)))
            except (ValueError, KeyError, TypeError) as error:
                raise ValueError(f"{path.name}, ligne {number} : {error}") from error
    return questions


def known_sections(versions: list[str] = config.VERSIONS) -> set[tuple[str, str, str]]:
    """Toutes les sections présentes dans les chunks : (version, page, chemin)."""
    sections = set()
    for version in versions:
        path = config.PROCESSED_DIR / f"chunks_{version}.jsonl"
        if not path.exists():
            raise SystemExit(
                f"{path.name} introuvable. Lance d'abord : "
                "python -m odoo_assistant.ingestion.pipeline"
            )
        with path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    chunk = json.loads(line)
                    sections.add((version, chunk["doc_id"], " > ".join(chunk["section_path"])))
    return sections


def check_questions(questions: list[Question], sections: set[tuple[str, str, str]]) -> list[str]:
    """Liste des problèmes trouvés dans le jeu ; une liste vide veut dire que tout va bien."""
    problems = []
    versions = set(config.VERSIONS) | {settings.BOTH_VERSIONS}
    seen = Counter(q.id for q in questions)
    problems += [f"{qid} : identifiant en double" for qid, n in seen.items() if n > 1]

    for q in questions:
        if q.lang not in settings.LANGS:
            problems.append(f"{q.id} : langue inconnue « {q.lang} »")
        if q.version not in versions:
            problems.append(f"{q.id} : version inconnue « {q.version} »")
        if q.type not in settings.EXPECTED_TOOLS:
            problems.append(f"{q.id} : type inconnu « {q.type} »")
        elif q.expected_tool != settings.EXPECTED_TOOLS[q.type]:
            problems.append(f"{q.id} : l'outil attendu ne correspond pas au type « {q.type} »")
        if not q.references:
            problems.append(f"{q.id} : aucune référence")
        for ref in q.references:
            if q.version != settings.BOTH_VERSIONS and ref.version != q.version:
                problems.append(f"{q.id} : référence en {ref.version} pour une question en {q.version}")
            if ref.key not in sections:
                problems.append(f"{q.id} : section introuvable [{ref.version}] {ref.doc_id} | {ref.section}")
    return problems


def main() -> None:
    questions = load_questions()
    problems = check_questions(questions, known_sections())
    n_refs = sum(len(q.references) for q in questions)
    print(f"{len(questions)} questions, {n_refs} références")
    for label, counts in [
        ("Types", Counter(q.type for q in questions)),
        ("Langues", Counter(q.lang for q in questions)),
        ("Versions", Counter(q.version for q in questions)),
    ]:
        print(f"  {label} : " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    if problems:
        print(f"\n{len(problems)} problème(s) :")
        for problem in problems:
            print(f"  - {problem}")
        raise SystemExit(1)
    print("\nToutes les références existent dans la documentation indexée.")


if __name__ == "__main__":
    main()
