"""Écriture des résultats : un fichier JSON complet et un rapport Markdown lisible."""
import json
from pathlib import Path

from odoo_assistant.benchmark import settings


def markdown_table(headers: list[str], rows: list[list]) -> str:
    """Tableau Markdown ; les nombres décimaux sont arrondis à 3 chiffres."""
    def cell(value) -> str:
        return f"{value:.3f}" if isinstance(value, float) else str(value)

    lines = ["| " + " | ".join(headers) + " |",
             "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


def save(name: str, results: dict, markdown: str, directory: Path | None = None) -> tuple[Path, Path]:
    """Écrit <name>.json et <name>.md dans le dossier des rapports."""
    directory = directory or settings.REPORTS_DIR
    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / f"{name}.json"
    md_path = directory / f"{name}.md"
    json_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(markdown, encoding="utf-8")
    return json_path, md_path
