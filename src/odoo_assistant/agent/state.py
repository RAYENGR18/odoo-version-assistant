"""État de l'agent : les informations qui circulent d'une étape à l'autre du graphe."""
import operator
from typing import Annotated, TypedDict

from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    question: str                  # question de l'utilisateur, telle qu'il l'a écrite
    version: str | None            # version d'Odoo visée ; None si la question en couvre plusieurs
    search_query: str              # question reformulée en anglais pour la recherche
    messages: Annotated[list, add_messages]  # échanges avec le modèle pour le choix des outils
    tool_rounds: int               # nombre de tours d'appels d'outils déjà effectués
    passages: list[dict]           # sources réunies ; leur rang donne le numéro de citation
    answer: str                    # réponse rédigée
    attempts: int                  # nombre de rédactions de la réponse
    citations: list[dict]          # sources effectivement citées
    invalid_citations: list[int]   # numéros cités qui ne correspondent à aucune source
    steps: Annotated[list[str], operator.add]  # journal des étapes, pour l'affichage
