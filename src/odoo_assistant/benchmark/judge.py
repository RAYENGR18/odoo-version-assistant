"""Le juge : un modèle de langage note chaque réponse avec une grille fixe.

Deux notes de 1 à 5, chacune avec une justification :
- fidélité : la réponse ne dit-elle que ce que disent les sources fournies ?
- justesse : la réponse donne-t-elle les points de la réponse de référence ?
"""
import json
import os
import re

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from odoo_assistant import config
from odoo_assistant.benchmark import settings
from odoo_assistant.rag.llm import API_KEY_NAMES

JUDGE_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "You evaluate answers given by an assistant for Odoo developers. You receive the "
     "question, a short reference answer written by a human, the sources given to the "
     "assistant, and the assistant's answer. Grade the answer with this fixed grid.\n\n"
     "faithfulness (is every statement supported by the sources?)\n"
     "  5: every statement is supported by the sources\n"
     "  4: one minor detail is not supported\n"
     "  3: several statements are not supported\n"
     "  2: most statements are not supported\n"
     "  1: the answer contradicts the sources or ignores them\n"
     "correctness (does the answer give the key points of the reference answer?)\n"
     "  5: all key points, no error\n"
     "  4: a minor point is missing or imprecise\n"
     "  3: partially correct, an important point is missing\n"
     "  2: mostly wrong or off-topic\n"
     "  1: wrong, or does not answer the question\n\n"
     "The answer may be in French or English; grade the content, not the language. "
     "Reply with a JSON object only, with the keys faithfulness, faithfulness_reason, "
     "correctness, correctness_reason. Each reason is one short sentence."),
    ("human",
     "Question:\n{question}\n\nReference answer:\n{reference}\n\n"
     "Sources:\n{sources}\n\nAssistant's answer:\n{answer}"),
])

SCORES = ("faithfulness", "correctness")


def make_llm(model: str) -> BaseChatModel:
    """Modèle du fournisseur du projet, sans nouvel essai interne.

    Le client du fournisseur attend tout seul après une erreur 429, et cette
    attente serait comptée dans le temps de réponse. Ici, c'est with_retries
    (generation.py) qui attend, hors du chronomètre.
    """
    key_name = API_KEY_NAMES.get(config.LLM_PROVIDER)
    if key_name and not os.getenv(key_name):
        raise SystemExit(f"Clé API absente : ajoute la ligne {key_name}=... dans le fichier .env.")
    return init_chat_model(model, model_provider=config.LLM_PROVIDER,
                           max_tokens=config.LLM_MAX_TOKENS, max_retries=0)


def make_judge() -> BaseChatModel:
    """Modèle juge : celui du projet, ou celui choisi dans BENCHMARK_JUDGE_MODEL."""
    return make_llm(settings.JUDGE_MODEL)


def format_sources(passages: list[dict]) -> str:
    """Sources numérotées comme dans la réponse, raccourcies pour limiter le coût."""
    blocks = []
    for number, p in enumerate(passages, start=1):
        text = p["text"][:settings.JUDGE_SOURCE_CHARS]
        blocks.append(f"[{number}] Odoo {p['version']} | {p['section']}\n{text}")
    return "\n\n".join(blocks) or "(no source)"


def parse_verdict(text: str) -> dict:
    """Extrait les notes du texte du juge ; refuse une réponse illisible.

    Certains modèles écrivent d'abord leur raisonnement entre <think> et </think> :
    il est retiré avant de chercher l'objet JSON.
    """
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        raise ValueError(f"le juge n'a pas renvoyé de JSON : {text[:200]!r}")
    data = json.loads(match.group(0))
    verdict = {}
    for name in SCORES:
        score = int(data[name])
        if not 1 <= score <= 5:
            raise ValueError(f"note {name} hors de la grille : {score}")
        verdict[name] = score
        verdict[f"{name}_reason"] = str(data.get(f"{name}_reason", ""))
    return verdict


async def judge_answer(llm: BaseChatModel, question: str, reference: str,
                       passages: list[dict], answer: str) -> dict:
    """Fait noter une réponse ; renvoie les notes, les justifications et le modèle juge."""
    chain = JUDGE_PROMPT | llm | StrOutputParser()
    text = await chain.ainvoke({
        "question": question, "reference": reference,
        "sources": format_sources(passages), "answer": answer,
    })
    return {**parse_verdict(text), "model": settings.JUDGE_MODEL}
