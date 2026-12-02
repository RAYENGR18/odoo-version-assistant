import asyncio

from langchain_core.documents import Document
from mcp import Client

from odoo_assistant.tools import server as mcp_server
from odoo_assistant.tools.docs import DocsToolbox, diff_lines, extract_alerts, similarity


def make_doc(version: str, doc_id: str, section: str, text: str) -> Document:
    return Document(
        page_content=f"{section}\n\n{text}",
        metadata={"version": version, "doc_id": doc_id, "section": section,
                  "url": f"https://example.org/{version}/{doc_id}.html"},
    )


OLD = [
    make_doc("18.0", "api", "API > XML-RPC", "Call the server with XML-RPC."),
    make_doc("18.0", "api", "External API > Logging in",
             "Odoo requires users of the API to be authenticated before they can query data."),
    make_doc("18.0", "orm", "ORM > Fields", "Fields are declared on the model.\nUse Char for text."),
    make_doc("18.0", "orm", "ORM > Search", "Use search() with a domain."),
]
NEW = [
    make_doc("19.0", "api", "API > JSON-2", "Send HTTP requests with a bearer token."),
    make_doc("19.0", "rpc_api", "External RPC API > Logging in",
             "Odoo requires users of the API to be authenticated before they can query most data."),
    make_doc("19.0", "api", "External JSON-2 API > Logging in",
             "Odoo requires users of the API to be authenticated with a bearer token "
             "before they can query data."),
    make_doc("19.0", "orm", "ORM > Fields", "Fields are declared on the model.\nUse Char for short text."),
    make_doc("19.0", "orm", "ORM > Search", "Use search() with a domain."),
    make_doc("19.0", "orm", "ORM > Security Pitfalls",
             "Avoid raw SQL.\n\nWarning:\n\n   Never build a query with string formatting.\n\nUse the ORM."),
]


class FakeSearcher:
    """Remplace la recherche : renvoie tous les passages de la version demandée."""

    def search(self, query, version=None, k=5, mode="hybrid"):
        if version not in (None, "18.0", "19.0"):
            raise ValueError(f"Version inconnue : {version}")
        documents = [d for d in OLD + NEW if version in (None, d.metadata["version"])]
        return documents[:k]


def make_toolbox() -> DocsToolbox:
    return DocsToolbox(searcher=FakeSearcher(), documents={"18.0": OLD, "19.0": NEW})


def test_search_docs_returns_text_without_breadcrumb():
    results = make_toolbox().search_docs("anything", version="18.0", k=2)
    assert len(results) == 2
    assert results[0] == {
        "version": "18.0", "section": "API > XML-RPC",
        "url": "https://example.org/18.0/api.html", "text": "Call the server with XML-RPC.",
    }


def test_compare_versions_gives_a_status_to_each_section():
    report = make_toolbox().compare_versions("anything", k=10)
    status = {s["section"]: s["status"] for s in report["sections"]}
    assert (report["old_version"], report["new_version"]) == ("18.0", "19.0")
    assert status["API > XML-RPC"] == "removed"
    assert status["API > JSON-2"] == "added"
    assert status["ORM > Fields"] == "modified"
    assert status["ORM > Search"] == "unchanged"
    fields = next(s for s in report["sections"] if s["section"] == "ORM > Fields")
    assert fields["changes"] == ["- Use Char for text.", "+ Use Char for short text."]


def test_renamed_section_is_reported_as_moved_not_removed():
    report = make_toolbox().compare_versions("anything", k=10)
    moved = [s for s in report["sections"] if s["status"] == "moved"]
    # Trouvée depuis l'ancienne et depuis la nouvelle version : signalée une seule fois.
    assert len(moved) == 1
    assert moved[0]["previous_section"] == "External API > Logging in"
    assert moved[0]["section"] == "External RPC API > Logging in"
    assert moved[0]["url"] == "https://example.org/19.0/rpc_api.html"
    assert moved[0]["changes"] == [
        "- Odoo requires users of the API to be authenticated before they can query data.",
        "+ Odoo requires users of the API to be authenticated before they can query most data.",
    ]


def test_rewritten_section_on_the_same_subject_stays_added():
    """Proche de l'ancienne section, mais celle-ci a un meilleur équivalent ailleurs."""
    report = make_toolbox().compare_versions("anything", k=10)
    status = {s["section"]: s["status"] for s in report["sections"]}
    assert status["External JSON-2 API > Logging in"] == "added"


def test_similarity_separates_a_rename_from_a_different_text():
    text = "Odoo requires users of the API to be authenticated before they can query data."
    assert similarity(text, text) == 1.0
    assert similarity(text, text.replace("query data", "query most data")) > 0.9
    assert similarity(text, "Send HTTP requests with a bearer token.") == 0.0


def test_diff_lines_ignores_blank_lines_and_indentation():
    assert diff_lines("a\n\n  b", "a\nb") == []


def test_extract_alerts_keeps_the_indented_block():
    text = "Intro.\n\nWarning:\n\n   Never do this.\n   Really.\n\nAfter."
    assert extract_alerts(text) == ["Warning: Never do this. Really."]


def test_find_troubleshooting_keeps_only_warning_passages():
    results = make_toolbox().find_troubleshooting("sql", version="19.0")
    assert [r["section"] for r in results] == ["ORM > Security Pitfalls"]
    assert results[0]["alerts"] == ["Warning: Never build a query with string formatting."]


def test_mcp_server_exposes_and_runs_the_three_tools(monkeypatch):
    """Passe par le protocole MCP : un client se connecte au serveur en mémoire."""
    monkeypatch.setattr(mcp_server, "get_toolbox", make_toolbox)

    async def scenario():
        async with Client(mcp_server.server) as client:
            tools = await client.list_tools()
            found = await client.call_tool("search_docs", {"query": "x", "version": "19.0", "k": 1})
            compared = await client.call_tool("compare_versions", {"topic": "x"})
            invalid = await client.call_tool("search_docs", {"query": "x", "version": "17.0"})
            return tools, found, compared, invalid

    tools, found, compared, invalid = asyncio.run(scenario())
    assert {t.name for t in tools.tools} == {"search_docs", "compare_versions", "find_troubleshooting"}
    assert found.structured_content["result"][0]["section"] == "API > JSON-2"
    assert compared.structured_content["new_version"] == "19.0"
    assert invalid.is_error and "Version inconnue" in invalid.content[0].text
