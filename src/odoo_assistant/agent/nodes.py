"""Les cinq étapes de l'agent.

Chaque étape reçoit l'état et renvoie uniquement ce qu'elle y change :
comprendre -> décider <-> agir -> répondre -> vérifier.
"""
import re

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.output_parsers import StrOutputParser
from mcp import MCPError

from odoo_assistant import config
from odoo_assistant.agent.mcp_tools import McpTools, ToolCallError, to_passages
from odoo_assistant.agent.state import AgentState
from odoo_assistant.rag.answer import (
    ANSWER_PROMPT, NO_SOURCE_TEXT, REWRITE_PROMPT, extract_citations, format_context,
)

DECIDE_PROMPT = """You are the planning step of an assistant for Odoo developers. \
Choose the documentation tool that will bring the passages needed to answer the question.

- Always call a tool first: you never answer from memory.
- Write tool arguments in English.
- Use compare_versions when the question is about what changed, what is new, or \
migrating between versions.
- Use find_troubleshooting when the user reports an error or asks what to be careful about.
- Use search_docs for any other question.
- After receiving results, call another tool only if an important part of the question \
is still not covered. Otherwise reply with the single word DONE."""

RETRY_TEXT = (
    "Your answer cited a source number that does not exist, or cited no source. "
    "Rewrite it using only the sources [1] to [{count}], with a citation after each statement."
)

# Outils dont l'argument "version" est imposé par l'agent, pas laissé au modèle.
VERSIONED_TOOLS = {"search_docs", "find_troubleshooting"}


def find_versions(question: str) -> list[str]:
    """Versions d'Odoo citées dans la question : "Odoo 18", "v19", "18.0"..."""
    found = []
    for version in config.VERSIONS:
        major = version.split(".")[0]
        if re.search(rf"(?<![\w.])v?{major}(?:\.0)?(?!\w|\.\d)", question, re.IGNORECASE):
            found.append(version)
    return found


def resolve_version(question: str) -> str | None:
    """Une version citée : on la prend. Plusieurs : None. Aucune : la plus récente."""
    found = find_versions(question)
    if len(found) == 1:
        return found[0]
    return None if found else config.DEFAULT_VERSION


def as_documents(passages: list[dict]) -> list[Document]:
    return [
        Document(page_content=f"{p['section']}\n\n{p['text']}", metadata={"version": p["version"]})
        for p in passages
    ]


class Nodes:
    """Les étapes partagent le modèle de langage et la connexion aux outils MCP."""

    def __init__(self, llm: BaseChatModel, tools: McpTools):
        self.tools = tools
        self.rewriter = REWRITE_PROMPT | llm | StrOutputParser()
        self.planner = llm.bind_tools(tools.schemas)  # le modèle voit la liste des outils
        self.writer = llm | StrOutputParser()

    async def understand(self, state: AgentState) -> dict:
        """Reformule la question en anglais et fixe la version visée."""
        question = state["question"]
        search_query = (await self.rewriter.ainvoke({"question": question})).strip()
        version = state.get("version") or resolve_version(question)
        label = version or "plusieurs versions"
        return {"search_query": search_query, "version": version,
                "steps": [f"comprendre : recherche « {search_query} », version {label}"]}

    async def decide(self, state: AgentState) -> dict:
        """Le modèle choisit l'outil à appeler, ou indique qu'il a ce qu'il lui faut."""
        version = state["version"] or "several versions are concerned"
        request = HumanMessage(
            f"Question: {state['question']}\n"
            f"English search query: {state['search_query']}\n"
            f"Odoo version: {version}"
        )
        response = await self.planner.ainvoke(
            [SystemMessage(DECIDE_PROMPT), request, *state.get("messages", [])]
        )
        calls = ", ".join(f"{c['name']}({c['args']})" for c in response.tool_calls)
        return {"messages": [response], "steps": [f"décider : {calls or 'aucun autre outil'}"]}

    async def act(self, state: AgentState) -> dict:
        """Exécute les outils demandés et range leurs résultats parmi les sources."""
        calls = list(state["messages"][-1].tool_calls)
        if not calls:  # garde-fou : sans outil demandé, on fait une recherche simple
            calls = [{"name": "search_docs", "args": {"query": state["search_query"]}, "id": None}]

        passages = list(state.get("passages", []))
        messages, steps = [], []
        for call in calls:
            arguments = dict(call["args"])
            if state["version"] and call["name"] in VERSIONED_TOOLS:
                arguments["version"] = state["version"]
            try:
                found = to_passages(call["name"], await self.tools.call(call["name"], arguments))
                new = [p for p in found if p not in passages]
                passages.extend(new)
                summary = f"{len(new)} passages: " + "; ".join(p["section"] for p in new)
            except (ToolCallError, MCPError) as error:
                new, summary = [], f"Error: {error}"
            if call["id"]:  # compte rendu pour le modèle, sans le texte complet
                messages.append(ToolMessage(content=summary, tool_call_id=call["id"]))
            steps.append(f"agir : {call['name']} -> {len(new)} sources")

        return {"passages": passages[:config.MAX_PASSAGES], "messages": messages,
                "tool_rounds": state.get("tool_rounds", 0) + 1, "steps": steps}

    async def respond(self, state: AgentState) -> dict:
        """Rédige la réponse à partir des sources numérotées."""
        passages = state.get("passages", [])
        attempts = state.get("attempts", 0) + 1
        if not passages:
            return {"answer": NO_SOURCE_TEXT, "attempts": attempts,
                    "steps": ["répondre : aucune source trouvée"]}

        messages = ANSWER_PROMPT.format_messages(
            context=format_context(as_documents(passages)), question=state["question"]
        )
        if attempts > 1:  # nouvelle rédaction après une vérification en échec
            messages += [AIMessage(state["answer"]),
                         HumanMessage(RETRY_TEXT.format(count=len(passages)))]
        answer = await self.writer.ainvoke(messages)
        return {"answer": answer, "attempts": attempts,
                "steps": [f"répondre : rédaction n°{attempts} à partir de {len(passages)} sources"]}

    def verify(self, state: AgentState) -> dict:
        """Contrôle que chaque numéro cité correspond à une source fournie."""
        passages = state.get("passages", [])
        valid, invalid = extract_citations(state["answer"], len(passages))
        citations = [
            {"number": n, "version": passages[n - 1]["version"],
             "section": passages[n - 1]["section"], "url": passages[n - 1]["url"]}
            for n in valid
        ]
        return {"citations": citations, "invalid_citations": invalid,
                "steps": [f"vérifier : {len(valid)} citations valides, {len(invalid)} invalides"]}


# --- Aiguillages : quelle étape vient ensuite ? ---------------------------------

def after_decide(state: AgentState) -> str:
    """Un outil demandé, ou encore aucune source : on agit. Sinon on rédige."""
    wants_tool = bool(state["messages"][-1].tool_calls)
    return "act" if wants_tool or not state.get("passages") else "respond"


def after_act(state: AgentState) -> str:
    """Retour au choix d'outil tant que la limite de tours n'est pas atteinte."""
    reported = bool(state["messages"]) and isinstance(state["messages"][-1], ToolMessage)
    return "decide" if reported and state["tool_rounds"] < config.MAX_TOOL_ROUNDS else "respond"


def after_verify(state: AgentState) -> str:
    """Une réponse mal citée est réécrite, dans la limite prévue."""
    badly_cited = bool(state["invalid_citations"]) or not state["citations"]
    can_retry = state["attempts"] < config.MAX_ANSWER_ATTEMPTS
    return "respond" if state.get("passages") and badly_cited and can_retry else "end"
