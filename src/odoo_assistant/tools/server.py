"""Serveur MCP : met les outils de documentation Odoo à disposition d'un modèle.

    python -m odoo_assistant.tools.server

MCP (Model Context Protocol) est un standard : tout client compatible peut
découvrir ces outils et les appeler. Le serveur dialogue par l'entrée et la
sortie standard (transport "stdio") : c'est le client qui le lance.

La description de chaque outil est en anglais car c'est le modèle de langage qui
la lit pour décider quel outil utiliser.
"""
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from odoo_assistant import config
from odoo_assistant.tools.docs import get_toolbox

VERSIONS = " and ".join(config.VERSIONS)

server = MCPServer(
    "odoo-docs",
    instructions=f"Tools to query the official Odoo developer documentation, versions {VERSIONS}.",
)


def run_tool(tool, *args):
    """Appelle un outil ; un argument invalide devient un message lisible par le modèle."""
    try:
        return tool(*args)
    except ValueError as error:
        raise ToolError(str(error)) from error


@server.tool()
def search_docs(query: str, version: str | None = None, k: int = 5) -> list[dict]:
    """Search the Odoo developer documentation.

    Use it for any question about how to do something in Odoo.

    Args:
        query: what to look for, in English.
        version: restrict the search to one Odoo version ("18.0" or "19.0").
            Leave empty to search all versions.
        k: number of passages to return (1 to 10).

    Returns passages with their version, section, url and text.
    """
    return run_tool(get_toolbox().search_docs, query, version, k)


@server.tool()
def compare_versions(topic: str, k: int = 4) -> dict[str, Any]:
    """Compare what two Odoo versions say about a topic.

    Use it when the question is about what changed, what is new, or how to
    migrate between versions.

    Args:
        topic: the subject to compare, in English.
        k: number of sections examined in each version (1 to 10).

    Returns, for each section, a status: "added", "removed", "modified" (with
    the changed lines), "unchanged", or "moved" when the same content now sits
    under another page or title (its former title is in "previous_section").
    """
    return run_tool(get_toolbox().compare_versions, topic, k)


@server.tool()
def find_troubleshooting(problem: str, version: str | None = None, k: int = 5) -> list[dict]:
    """Find warnings, pitfalls and debugging advice related to a problem.

    Use it when the user describes an error, an unexpected behaviour, or asks
    what to be careful about.

    Args:
        problem: description of the problem, in English.
        version: restrict the search to one Odoo version ("18.0" or "19.0").
        k: number of passages to return (1 to 10).

    Returns passages with their warnings listed in "alerts".
    """
    return run_tool(get_toolbox().find_troubleshooting, problem, version, k)


if __name__ == "__main__":
    server.run(transport="stdio")
