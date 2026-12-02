"""Assemble les étapes de l'agent en un graphe LangGraph.

    comprendre -> décider <-> agir -> répondre -> vérifier -> fin
                                         ^------------'  (une réécriture au plus)
"""
from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph

from odoo_assistant.agent.mcp_tools import McpTools
from odoo_assistant.agent.nodes import Nodes, after_act, after_decide, after_verify
from odoo_assistant.agent.state import AgentState
from odoo_assistant.rag.llm import get_llm


def build_graph(llm: BaseChatModel, tools: McpTools):
    """Déclare les étapes, puis les flèches qui les relient."""
    nodes = Nodes(llm, tools)
    graph = StateGraph(AgentState)

    graph.add_node("understand", nodes.understand)
    graph.add_node("decide", nodes.decide)
    graph.add_node("act", nodes.act)
    graph.add_node("respond", nodes.respond)
    graph.add_node("verify", nodes.verify)

    graph.add_edge(START, "understand")
    graph.add_edge("understand", "decide")
    graph.add_conditional_edges("decide", after_decide, {"act": "act", "respond": "respond"})
    graph.add_conditional_edges("act", after_act, {"decide": "decide", "respond": "respond"})
    graph.add_edge("respond", "verify")
    graph.add_conditional_edges("verify", after_verify, {"respond": "respond", "end": END})
    return graph.compile()


class Assistant:
    """L'agent prêt à l'emploi : ouvre la connexion MCP et construit le graphe.

        async with Assistant() as assistant:
            result = await assistant.ask("Comment définir un champ calculé ?")
    """

    def __init__(self, llm: BaseChatModel | None = None, server=None):
        self.llm = llm
        self.tools = McpTools(server)
        self.graph = None

    async def __aenter__(self) -> "Assistant":
        llm = self.llm or get_llm()
        await self.tools.__aenter__()
        self.graph = build_graph(llm, self.tools)
        return self

    async def __aexit__(self, *error) -> None:
        await self.tools.__aexit__(*error)

    async def ask(self, question: str, version: str | None = None) -> AgentState:
        """Pose une question ; `version` force une version, sinon elle est déduite."""
        return await self.graph.ainvoke({"question": question, "version": version})
