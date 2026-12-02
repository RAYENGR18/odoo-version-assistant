"""Pose une question à l'agent depuis le terminal.

    python -m odoo_assistant.agent.run "Qu'est-ce qui a changé dans l'API externe entre Odoo 18 et 19 ?"
"""
import argparse
import asyncio

from odoo_assistant import config
from odoo_assistant.agent.graph import Assistant


async def main() -> None:
    parser = argparse.ArgumentParser(description="Agent de documentation Odoo")
    parser.add_argument("question", help="en français ou en anglais")
    parser.add_argument("--version", choices=config.VERSIONS, help="forcer une version")
    args = parser.parse_args()

    async with Assistant() as assistant:
        result = await assistant.ask(args.question, args.version)

    print("\nÉtapes :")
    for step in result["steps"]:
        print(f"  - {step}")
    print(f"\n{result['answer']}\n")
    if result["citations"]:
        print("Sources :")
        for c in result["citations"]:
            print(f"  [{c['number']}] Odoo {c['version']} | {c['section']}\n      {c['url']}")
    else:
        print("Attention : la réponse ne cite aucune source.")
    if result["invalid_citations"]:
        print(f"Attention : numéros cités sans source correspondante : {result['invalid_citations']}")


if __name__ == "__main__":
    asyncio.run(main())
