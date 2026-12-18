"""Réglages du benchmark, séparés de config.py pour ne pas modifier le projet."""
from odoo_assistant import config

# --- Fichiers -----------------------------------------------------------------
EVAL_DIR = config.DATA_DIR / "eval"
QUESTIONS_PATH = EVAL_DIR / "questions.jsonl"       # jeu d'évaluation, versionné dans Git
REPORTS_DIR = config.ROOT / "reports" / "benchmark"  # résultats JSON et rapports Markdown

# --- Jeu d'évaluation ---------------------------------------------------------
LANGS = ("fr", "en")
BOTH_VERSIONS = "both"  # question qui porte sur les deux versions (comparaison)

# --- Évaluation de la recherche -----------------------------------------------
KS = (1, 3, 5, 10)  # valeurs de k pour Recall@k ; la plus grande fixe la profondeur de recherche

# Type de question -> outil que l'agent devrait choisir.
EXPECTED_TOOLS = {
    "recherche": "search_docs",
    "comparaison": "compare_versions",
    "depannage": "find_troubleshooting",
}
