"""Réglages du benchmark, séparés de config.py pour ne pas modifier le projet."""
import os

from odoo_assistant import config

# --- Fichiers -----------------------------------------------------------------
EVAL_DIR = config.DATA_DIR / "eval"
QUESTIONS_PATH = EVAL_DIR / "questions.jsonl"       # jeu d'évaluation, versionné dans Git
REPORTS_DIR = config.ROOT / "reports" / "benchmark"  # résultats JSON et rapports Markdown
CACHE_DIR = REPORTS_DIR / "cache"                    # réponses déjà obtenues, pour ne pas payer deux fois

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

# --- Évaluation des réponses de l'agent ---------------------------------------
# Le juge est par défaut le même modèle que celui qui répond (biais signalé dans
# le rapport) ; un autre modèle du même fournisseur peut être choisi dans .env.
JUDGE_MODEL = os.getenv("BENCHMARK_JUDGE_MODEL", config.LLM_MODEL)
JUDGE_SOURCE_CHARS = 800      # longueur maximale de chaque source montrée au juge
PAUSE_SECONDS = 2             # pause entre deux questions (limite de requêtes par minute)
RETRY_WAITS = (10, 20, 40)    # attentes successives après une erreur 429 (trop de requêtes)
TOOL_RETRIES = 2              # nouveaux essais quand le fournisseur refuse un appel d'outil mal formé
