"""Logique des trois outils de documentation.

Ce fichier ne dépend pas de MCP : il contient le travail réel de chaque outil,
ce qui permet de le tester seul. Le serveur MCP (server.py) ne fait que
l'exposer.
"""
import difflib
import re
from functools import cache
from itertools import zip_longest

from langchain_core.documents import Document

from odoo_assistant import config
from odoo_assistant.rag.search import HybridSearcher

MAX_K = 10                      # nombre maximal de résultats par appel
TROUBLESHOOTING_CANDIDATES = 30  # passages examinés avant de filtrer
MAX_DIFF_LINES = 30             # lignes de différence renvoyées par section
EXCERPT_CHARS = 600             # longueur de l'extrait d'une section ajoutée ou supprimée
MOVED_SIMILARITY = 0.7          # au-delà, deux sections sont la même, déplacée ou renommée

# Encadré d'alerte produit par l'ingestion : "Warning:", "Danger:"...
ALERT_LINE = re.compile(r"^(\s*)(Warning|Danger|Important|Caution|Tip):")
# Titres de section qui parlent d'erreurs, de pièges ou de débogage.
PROBLEM_TITLE = re.compile(
    r"pitfall|debug|troubleshoot|error|common (issues|mistakes)|known issues|faq", re.I
)


def body(doc: Document) -> str:
    """Texte du passage sans le fil d'Ariane placé en première ligne."""
    return doc.page_content.split("\n\n", 1)[-1]


def passage(doc: Document) -> dict:
    """Forme sous laquelle un passage est renvoyé par les outils."""
    return {
        "version": doc.metadata["version"],
        "section": doc.metadata["section"],
        "url": doc.metadata["url"],
        "text": body(doc),
    }


def extract_alerts(text: str) -> list[str]:
    """Extrait les encadrés d'alerte : la ligne "Warning:" et son contenu indenté."""
    lines = text.split("\n")
    alerts = []
    i = 0
    while i < len(lines):
        match = ALERT_LINE.match(lines[i])
        if not match:
            i += 1
            continue
        indent = len(match.group(1))
        block = [lines[i]]
        i += 1
        while i < len(lines) and (
            not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > indent
        ):
            block.append(lines[i])
            i += 1
        alerts.append(" ".join(" ".join(block).split()))
    return alerts


def diff_lines(old_text: str, new_text: str) -> list[str]:
    """Lignes retirées ("- ...") et ajoutées ("+ ...") entre deux textes."""
    old = [line.strip() for line in old_text.splitlines() if line.strip()]
    new = [line.strip() for line in new_text.splitlines() if line.strip()]
    changes = [
        f"{line[0]} {line[1:]}"
        for line in difflib.unified_diff(old, new, lineterm="", n=0)
        if line[:1] in "+-" and not line.startswith(("+++", "---"))
    ]
    return changes[:MAX_DIFF_LINES]


def similarity(first: str, second: str) -> float:
    """Ressemblance entre deux textes, de 0 (rien en commun) à 1 (identiques).

    La comparaison se fait mot par mot. Les deux tests rapides écartent tout de
    suite les textes trop différents, sans faire le calcul complet.
    """
    matcher = difflib.SequenceMatcher(None, first.split(), second.split(), autojunk=False)
    if matcher.real_quick_ratio() < MOVED_SIMILARITY or matcher.quick_ratio() < MOVED_SIMILARITY:
        return 0.0
    return matcher.ratio()


class DocsToolbox:
    """Regroupe les trois outils et les données dont ils ont besoin."""

    def __init__(self, searcher=None, documents: dict[str, list[Document]] | None = None):
        self.searcher = searcher or HybridSearcher()
        if documents is None:
            documents = {v: self.searcher.keyword[v].documents for v in config.VERSIONS}
        # Pour chaque version : (page, section) -> texte complet de la section.
        self.sections = {v: self._group_by_section(docs) for v, docs in documents.items()}
        # Sections sans équivalent de même page et de même titre dans l'autre version :
        # ce sont les seules candidates à un déplacement ou à un renommage.
        old, new = config.VERSIONS[0], config.VERSIONS[-1]
        self.unmatched = {
            old: [key for key in self.sections[old] if key not in self.sections[new]],
            new: [key for key in self.sections[new] if key not in self.sections[old]],
        }

    @staticmethod
    def _group_by_section(documents: list[Document]) -> dict[tuple[str, str], dict]:
        sections: dict[tuple[str, str], dict] = {}
        for doc in documents:
            key = (doc.metadata["doc_id"], doc.metadata["section"])
            entry = sections.setdefault(key, {"url": doc.metadata["url"], "text": ""})
            entry["text"] = f"{entry['text']}\n\n{body(doc)}".strip()
        return sections

    def _closest(self, text: str, version: str) -> tuple[str, str] | None:
        """Section de `version` dont le texte ressemble le plus à `text`, si assez proche."""
        best_key, best_score = None, MOVED_SIMILARITY
        for key in self.unmatched[version]:
            score = similarity(text, self.sections[version][key]["text"])
            if score >= best_score:
                best_key, best_score = key, score
        return best_key

    def _find_moved(self, key: tuple[str, str], source: str, target: str) -> tuple[str, str] | None:
        """Nouvel emplacement, dans `target`, de la section `key` de `source`.

        Le rapprochement doit être réciproque : chacune des deux sections est la
        plus proche de l'autre. Sans cela, une section réécrite sur le même sujet
        serait prise à tort pour l'ancienne.
        """
        candidate = self._closest(self.sections[source][key]["text"], target)
        if candidate and self._closest(self.sections[target][candidate]["text"], source) == key:
            return candidate
        return None

    @staticmethod
    def _clamp(k: int) -> int:
        return max(1, min(k, MAX_K))

    def search_docs(self, query: str, version: str | None = None, k: int = 5) -> list[dict]:
        """Recherche hybride, avec filtre de version facultatif."""
        return [passage(doc) for doc in self.searcher.search(query, version=version, k=self._clamp(k))]

    def compare_versions(self, topic: str, k: int = 4) -> dict:
        """Compare, section par section, ce que disent les deux versions sur un sujet.

        Une section est d'abord repérée par sa page et son titre. Si elle n'est
        pas retrouvée ainsi, on cherche une section au texte presque identique :
        elle a alors été déplacée ou renommée ("moved"), pas supprimée.
        Limite connue : une section à la fois renommée et largement réécrite
        apparaît comme supprimée puis ajoutée.
        """
        old, new = config.VERSIONS[0], config.VERSIONS[-1]
        k = self._clamp(k)
        found_old = self.searcher.search(topic, version=old, k=k)
        found_new = self.searcher.search(topic, version=new, k=k)

        # Sections trouvées dans l'une ou l'autre version, sans doublon.
        keys: list[tuple[str, str]] = []
        for pair in zip_longest(found_new, found_old):
            for doc in pair:
                if doc is None:
                    continue
                key = (doc.metadata["doc_id"], doc.metadata["section"])
                if key not in keys:
                    keys.append(key)

        sections = []
        moves_seen = set()  # un déplacement peut être trouvé depuis ses deux extrémités
        for key in keys:
            before = self.sections[old].get(key)
            after = self.sections[new].get(key)
            old_key = new_key = key
            if before is None:    # absente de l'ancienne version sous ce nom
                old_key = self._find_moved(key, new, old)
                before = self.sections[old].get(old_key)
            elif after is None:   # absente de la nouvelle version sous ce nom
                new_key = self._find_moved(key, old, new)
                after = self.sections[new].get(new_key)

            entry = {"section": (new_key or old_key)[1], "url": (after or before)["url"]}
            if before and after:
                same = before["text"].split() == after["text"].split()
                if old_key != new_key:
                    if (old_key, new_key) in moves_seen:
                        continue
                    moves_seen.add((old_key, new_key))
                    entry["status"] = "moved"
                    entry["previous_section"] = old_key[1]
                else:
                    entry["status"] = "unchanged" if same else "modified"
                if not same:
                    entry["changes"] = diff_lines(before["text"], after["text"])
            elif after:
                entry["status"] = "added"
                entry["excerpt"] = after["text"][:EXCERPT_CHARS]
            else:
                entry["status"] = "removed"
                entry["excerpt"] = before["text"][:EXCERPT_CHARS]
            sections.append(entry)
        return {"topic": topic, "old_version": old, "new_version": new, "sections": sections}

    def find_troubleshooting(self, problem: str, version: str | None = None,
                             k: int = 5) -> list[dict]:
        """Passages d'avertissement, de pièges ou de débogage liés à un problème."""
        candidates = self.searcher.search(problem, version=version, k=TROUBLESHOOTING_CANDIDATES)
        results = []
        for doc in candidates:
            alerts = extract_alerts(body(doc))
            if alerts or PROBLEM_TITLE.search(doc.metadata["section"]):
                results.append({**passage(doc), "alerts": alerts})
            if len(results) == self._clamp(k):
                break
        return results


@cache
def get_toolbox() -> DocsToolbox:
    """Charge les index une seule fois, au premier appel d'un outil."""
    return DocsToolbox()
