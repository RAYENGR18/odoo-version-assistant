from odoo_assistant.web import session as web
from odoo_assistant.web.session import AssistantSession, link_citations, to_reply

SOURCES = [{"number": 1, "version": "19.0", "section": "ORM > Fields",
            "url": "https://example.org/fields.html"}]

STATE = {
    "question": "Comment ?", "version": "19.0", "answer": "Utilisez compute [1].",
    "citations": SOURCES, "steps": ["comprendre : ...", "décider : search_docs(...)"],
    "invalid_citations": [],
}


class FakeAssistant:
    """Remplace l'agent : enregistre les appels et renvoie toujours le même état."""

    def __init__(self):
        self.calls = []
        self.opened = self.closed = False

    async def __aenter__(self):
        self.opened = True
        return self

    async def __aexit__(self, *error):
        self.closed = True

    async def ask(self, question, version=None):
        self.calls.append((question, version))
        return STATE


def test_reply_keeps_what_the_page_displays():
    reply = to_reply("Comment ?", STATE)
    assert reply.answer == "Utilisez compute [1]."
    assert reply.version == "19.0"
    assert reply.sources == SOURCES and len(reply.steps) == 2


def test_citations_become_links_to_their_page():
    assert link_citations("Utilisez compute [1].", SOURCES) == (
        "Utilisez compute [\\[1\\]](https://example.org/fields.html)."
    )


def test_unknown_numbers_and_code_are_left_unchanged():
    text = "Voir [7]. Prenez `records[1]` puis :\n```python\nx = values[1]\n```"
    assert link_citations(text, SOURCES) == text


def test_session_passes_questions_to_the_agent_and_closes_it():
    assistant = FakeAssistant()
    session = AssistantSession(assistant=assistant)
    reply = session.ask("Comment ?", "18.0")
    session.close()
    assert assistant.opened and assistant.closed
    assert assistant.calls == [("Comment ?", "18.0")]
    assert reply.sources[0]["url"] == "https://example.org/fields.html"


class BrokenAssistant(FakeAssistant):
    """Un agent qui ne démarre pas (serveur MCP introuvable, par exemple)."""

    async def __aenter__(self):
        raise RuntimeError("serveur introuvable")


def test_startup_error_is_reported_instead_of_waiting_forever():
    try:
        AssistantSession(assistant=BrokenAssistant())
    except RuntimeError as error:
        assert "serveur introuvable" in str(error)
    else:
        raise AssertionError("l'erreur de démarrage aurait dû remonter")


def test_missing_data_names_the_command_to_run(tmp_path, monkeypatch):
    monkeypatch.setattr(web.config, "PROCESSED_DIR", tmp_path / "processed")
    monkeypatch.setattr(web.config, "INDEX_DIR", tmp_path / "index")
    assert web.missing_data() == "python -m odoo_assistant.ingestion.pipeline"

    (tmp_path / "processed").mkdir()
    for version in web.config.VERSIONS:
        (tmp_path / "processed" / f"chunks_{version}.jsonl").write_text("", encoding="utf-8")
    assert web.missing_data() == "python -m odoo_assistant.rag.index"

    (tmp_path / "index").mkdir()
    (tmp_path / "index" / "chroma.sqlite3").write_text("", encoding="utf-8")
    assert web.missing_data() is None


# --- Affichage (ui.py) et textes (texts.py) -------------------------------------------
from odoo_assistant.web import ui  # noqa: E402
from odoo_assistant.web.session import Reply  # noqa: E402
from odoo_assistant.web.texts import TEXTS  # noqa: E402

FR = TEXTS["fr"]


def test_both_languages_have_the_same_texts():
    assert set(TEXTS["fr"]) == set(TEXTS["en"])


def test_doc_path_is_read_from_the_url():
    url = "https://www.odoo.com/documentation/18.0/developer/reference/orm.html"
    assert ui.doc_path(url) == "developer › reference › orm"
    assert ui.doc_path("https://example.org/page") == ""


def test_source_cards_escape_text_and_refuse_odd_links():
    sources = [{"number": 1, "version": "19.0", "section": "<script>x</script>",
                "url": "javascript:alert(1)"}]
    cards = ui.source_cards(sources)
    assert "<script>" not in cards and "&lt;script&gt;" in cards
    assert 'href="#"' in cards


def test_steps_are_named_in_the_chosen_language():
    assert ui.parse_step("agir : search_docs -> 3 sources") == ("agir", "search_docs → 3 sources")
    assert "<b>Tool</b>" in ui.steps_html(["agir : search_docs -> 3 sources"], TEXTS["en"])
    assert "<b>inconnu</b>" in ui.steps_html(["inconnu : ..."], FR)


def test_meta_line_shows_version_sources_and_time():
    reply = Reply("q", "a", "18.0", sources=SOURCES, seconds=3.21)
    assert ui.meta_line(reply, FR) == "Odoo 18.0 · 1 source · 3.2 s"
    assert ui.meta_line(Reply("q", "a", None), FR) == "Odoo 18.0 et 19.0"


def test_errors_become_plain_sentences():
    credit = Exception("Error code: 400 - Your credit balance is too low to access the API")
    assert ui.friendly_error(credit, FR) == FR["error_credit"]
    assert ui.friendly_error(Exception("invalid x-api-key"), FR) == FR["error_key"]
    assert ui.friendly_error(TimeoutError(), FR) == FR["error_timeout"]
    assert ui.friendly_error(ValueError("autre"), FR) == FR["error_generic"]


def test_session_measures_the_answer_time():
    session = AssistantSession(FakeAssistant())
    try:
        assert session.ask("Comment ?").seconds >= 0
    finally:
        session.close()
