import asyncio

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from test_tools import make_toolbox

from odoo_assistant.agent.graph import Assistant
from odoo_assistant.agent.mcp_tools import to_passages
from odoo_assistant.agent.nodes import find_versions, resolve_version
from odoo_assistant.tools import server as mcp_server


class ScriptedModel(GenericFakeChatModel):
    """Faux modèle : rend, dans l'ordre, les messages prévus par le test."""

    def bind_tools(self, tools, **kwargs):
        return self


def tool_call(name: str, **arguments) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": arguments, "id": f"call-{name}"}])


def run_agent(monkeypatch, question: str, *replies, version=None):
    """Lance l'agent complet : faux modèle, mais vrai graphe et vrai protocole MCP."""
    monkeypatch.setattr(mcp_server, "get_toolbox", make_toolbox)
    messages = [r if isinstance(r, AIMessage) else AIMessage(content=r) for r in replies]

    async def scenario():
        llm = ScriptedModel(messages=iter(messages))
        async with Assistant(llm=llm, server=mcp_server.server) as assistant:
            return await assistant.ask(question, version)

    return asyncio.run(scenario())


def test_versions_are_read_from_the_question():
    assert find_versions("Comment faire en Odoo 18 ?") == ["18.0"]
    assert find_versions("what changed between v18 and 19.0?") == ["18.0", "19.0"]
    assert find_versions("show 18.5 items since 2018") == []
    assert resolve_version("in Odoo 18") == "18.0"
    assert resolve_version("between 18 and 19") is None   # plusieurs versions
    assert resolve_version("how to do it?") == "19.0"      # aucune : la plus récente


def test_comparison_result_becomes_citable_passages():
    result = {"old_version": "18.0", "new_version": "19.0", "sections": [
        {"section": "RPC API", "previous_section": "API", "status": "moved",
         "url": "https://example.org/rpc.html", "changes": ["- old line", "+ new line"]},
    ]}
    passage = to_passages("compare_versions", result)[0]
    assert passage["version"] == "18.0 -> 19.0" and passage["section"] == "RPC API"
    assert "Moved between Odoo 18.0 -> 19.0." in passage["text"]
    assert "Previous title: API" in passage["text"] and "+ new line" in passage["text"]


def test_agent_follows_the_tool_chosen_by_the_model(monkeypatch):
    result = run_agent(
        monkeypatch, "Qu'est-ce qui a changé entre Odoo 18 et 19 ?",
        "what changed in the API",                      # comprendre
        tool_call("compare_versions", topic="API"),    # décider
        "DONE",                                         # décider : rien de plus
        "La page API a été déplacée [1].",              # répondre
    )
    assert result["version"] is None
    assert result["search_query"] == "what changed in the API"
    assert any("compare_versions" in step for step in result["steps"])
    assert result["passages"][0]["version"] == "18.0 -> 19.0"
    assert [c["number"] for c in result["citations"]] == [1]
    assert result["attempts"] == 1 and result["invalid_citations"] == []


def test_agent_imposes_the_version_on_the_search(monkeypatch):
    result = run_agent(
        monkeypatch, "How do I call the API in Odoo 18?",
        "call the API",
        tool_call("search_docs", query="call the API", version="19.0"),  # mauvaise version
        "DONE",
        "Use XML-RPC [1].",
    )
    assert result["version"] == "18.0"
    assert {p["version"] for p in result["passages"]} == {"18.0"}


def test_badly_cited_answer_is_rewritten_once(monkeypatch):
    result = run_agent(
        monkeypatch, "How do fields work?",
        "fields",
        tool_call("search_docs", query="fields"),
        "DONE",
        "Fields are declared on the model [42].",   # numéro inexistant
        "Fields are declared on the model [1].",    # réécriture
    )
    assert result["attempts"] == 2
    assert result["invalid_citations"] == []
    assert result["answer"] == "Fields are declared on the model [1]."


def test_agent_searches_even_if_the_model_asks_for_no_tool(monkeypatch):
    result = run_agent(
        monkeypatch, "How do fields work?",
        "fields",
        "I already know the answer.",   # décider : aucun outil demandé
        "Fields are declared [1].",
    )
    assert any(step.startswith("agir : search_docs") for step in result["steps"])
    assert result["passages"] and result["citations"]
