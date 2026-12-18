import json

import pytest

from odoo_assistant import config
from odoo_assistant.benchmark.dataset import (
    check_questions, known_sections, load_questions, parse_question,
)


def make_question(**changes) -> dict:
    """Question valide, modifiable champ par champ pour chaque test."""
    question = {
        "id": "R18-01", "question": "Comment définir un champ calculé ?",
        "query_en": "define a computed field", "lang": "fr", "version": "18.0",
        "type": "recherche", "expected_tool": "search_docs",
        "references": [{"version": "18.0", "doc_id": "developer/reference/backend/orm",
                        "section": "ORM API > Computed Fields"}],
        "reference_answer": "Avec compute=... et @api.depends.",
    }
    return {**question, **changes}


SECTIONS = {("18.0", "developer/reference/backend/orm", "ORM API > Computed Fields")}


def test_valid_question_has_no_problem():
    assert check_questions([parse_question(make_question())], SECTIONS) == []


def test_missing_section_is_reported():
    ref = {"version": "18.0", "doc_id": "developer/reference/backend/orm", "section": "Inventée"}
    problems = check_questions([parse_question(make_question(references=[ref]))], SECTIONS)
    assert problems == ["R18-01 : section introuvable [18.0] developer/reference/backend/orm | Inventée"]


def test_inconsistent_fields_are_reported():
    questions = [
        parse_question(make_question(expected_tool="compare_versions")),
        parse_question(make_question(id="R19-01", version="19.0", lang="de")),
        parse_question(make_question(id="R19-01")),
    ]
    problems = check_questions(questions, SECTIONS)
    assert "R18-01 : l'outil attendu ne correspond pas au type « recherche »" in problems
    assert "R19-01 : langue inconnue « de »" in problems
    assert "R19-01 : référence en 18.0 pour une question en 19.0" in problems
    assert "R19-01 : identifiant en double" in problems


def test_comparison_question_accepts_references_from_both_versions():
    refs = [{"version": "18.0", "doc_id": "a", "section": "A"},
            {"version": "19.0", "doc_id": "a", "section": "A"}]
    question = parse_question(make_question(
        id="C-01", version="both", type="comparaison",
        expected_tool="compare_versions", references=refs,
    ))
    sections = {("18.0", "a", "A"), ("19.0", "a", "A")}
    assert check_questions([question], sections) == []


def test_load_questions_reports_the_faulty_line(tmp_path):
    path = tmp_path / "questions.jsonl"
    incomplete = {k: v for k, v in make_question().items() if k != "query_en"}
    path.write_text(json.dumps(make_question()) + "\n" + json.dumps(incomplete) + "\n",
                    encoding="utf-8")
    with pytest.raises(ValueError, match="ligne 2 : champs manquants : query_en"):
        load_questions(path)


def test_known_sections_reads_the_chunks(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROCESSED_DIR", tmp_path)
    chunk = {"doc_id": "developer/reference/views", "section_path": ["Views", "List view"]}
    (tmp_path / "chunks_18.0.jsonl").write_text(json.dumps(chunk) + "\n", encoding="utf-8")
    assert known_sections(["18.0"]) == {("18.0", "developer/reference/views", "Views > List view")}
