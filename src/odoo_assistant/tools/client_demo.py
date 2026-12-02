"""Client MCP de démonstration : lance le serveur et appelle ses trois outils.

    python -m odoo_assistant.tools.client_demo

Le client démarre le serveur dans un processus séparé, lui demande la liste de
ses outils, puis les appelle un par un, comme le ferait un modèle de langage.
"""
import asyncio
import sys

from mcp import Client, StdioServerParameters

SERVER = StdioServerParameters(
    command=sys.executable, args=["-m", "odoo_assistant.tools.server"]
)


def data(result):
    """Contenu structuré renvoyé par un outil (une liste est rangée sous "result")."""
    if result.is_error:
        raise RuntimeError(result.content[0].text)
    content = result.structured_content
    return content["result"] if set(content) == {"result"} else content


async def main() -> None:
    async with Client(SERVER) as client:
        tools = await client.list_tools()
        print("Outils proposés par le serveur :")
        for tool in tools.tools:
            print(f"  - {tool.name} : {tool.description.splitlines()[0]}")

        print('\n1. search_docs("define a computed field", version="19.0")')
        result = await client.call_tool(
            "search_docs", {"query": "define a computed field", "version": "19.0", "k": 3}
        )
        for item in data(result):
            print(f"   [{item['version']}] {item['section']}\n      {item['url']}")

        print('\n2. compare_versions("external API")')
        result = await client.call_tool("compare_versions", {"topic": "external API", "k": 3})
        comparison = data(result)
        print(f"   De {comparison['old_version']} à {comparison['new_version']} :")
        for item in comparison["sections"]:
            origin = f"{item['previous_section']}  ->  " if "previous_section" in item else ""
            detail = f" ({len(item['changes'])} lignes changées)" if "changes" in item else ""
            print(f"   {item['status']:<9} {origin}{item['section']}{detail}")

        print('\n3. find_troubleshooting("SQL injection", version="19.0")')
        result = await client.call_tool(
            "find_troubleshooting", {"problem": "SQL injection", "version": "19.0", "k": 3}
        )
        for item in data(result):
            print(f"   [{item['version']}] {item['section']}")
            for alert in item["alerts"][:1]:
                print(f"      {alert[:150]}...")


if __name__ == "__main__":
    asyncio.run(main())
