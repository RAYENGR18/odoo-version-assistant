"""Accès de l'agent aux outils du serveur MCP.

L'agent est un client MCP : il lance le serveur, lit la liste de ses outils
pour la présenter au modèle, puis appelle l'outil que le modèle a choisi.
"""
import sys

from mcp import Client, StdioServerParameters

SERVER = StdioServerParameters(
    command=sys.executable, args=["-m", "odoo_assistant.tools.server"]
)
LABELS = {"added": "Added", "removed": "Removed", "modified": "Modified",
          "unchanged": "Unchanged", "moved": "Moved"}


class ToolCallError(Exception):
    """L'outil a refusé l'appel (argument invalide, par exemple)."""


class McpTools:
    """Connexion ouverte vers le serveur MCP, à utiliser avec `async with`."""

    def __init__(self, server=None):
        self.server = server or SERVER
        self.client: Client | None = None
        self.schemas: list[dict] = []

    async def __aenter__(self) -> "McpTools":
        self.client = Client(self.server)
        await self.client.__aenter__()
        listed = await self.client.list_tools()
        # Description de chaque outil, au format attendu par le modèle de langage.
        self.schemas = [
            {"name": t.name, "description": t.description, "input_schema": t.input_schema}
            for t in listed.tools
        ]
        return self

    async def __aexit__(self, *error) -> None:
        await self.client.__aexit__(*error)

    async def call(self, name: str, arguments: dict):
        """Appelle un outil et renvoie son résultat structuré."""
        result = await self.client.call_tool(name, arguments)
        if result.is_error:
            raise ToolCallError(result.content[0].text)
        content = result.structured_content
        return content["result"] if set(content) == {"result"} else content


def to_passages(tool_name: str, result) -> list[dict]:
    """Ramène le résultat d'un outil à une liste de sources citables.

    Chaque source a la même forme : version, section, url, text.
    """
    if tool_name == "compare_versions":
        versions = f"{result['old_version']} -> {result['new_version']}"
        passages = []
        for item in result["sections"]:
            lines = [f"{LABELS[item['status']]} between Odoo {versions}."]
            if "previous_section" in item:
                lines.append(f"Previous title: {item['previous_section']}")
            if item.get("changes"):
                lines.append("Changed lines (- removed, + added):")
                lines.extend(item["changes"])
            if "excerpt" in item:
                lines.append(item["excerpt"])
            passages.append({"version": versions, "section": item["section"],
                             "url": item["url"], "text": "\n".join(lines)})
        return passages

    passages = []
    for item in result:
        text = item["text"]
        if item.get("alerts"):
            text += "\n\nWarnings in this passage:\n" + "\n".join(item["alerts"])
        passages.append({"version": item["version"], "section": item["section"],
                         "url": item["url"], "text": text})
    return passages
