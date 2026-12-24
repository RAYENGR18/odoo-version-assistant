"""Pont entre l'interface web et l'agent.

Streamlit relance le script de la page à chaque action de l'utilisateur, de façon
synchrone. L'agent, lui, est asynchrone et garde une connexion ouverte vers le
serveur MCP. On le fait donc vivre dans sa propre boucle d'événements, dans un fil
d'exécution (thread) qui reste ouvert entre deux questions : l'index et le serveur
MCP ne sont chargés qu'une fois.
"""
import asyncio
import re
import threading
import time
from dataclasses import dataclass, field

from odoo_assistant import config
from odoo_assistant.agent.graph import Assistant
from odoo_assistant.rag.llm import get_llm

ANSWER_TIMEOUT = 180  # secondes accordées à l'agent pour une question
START_TIMEOUT = 60    # secondes accordées au démarrage du serveur MCP


class ConfigError(Exception):
    """L'assistant ne peut pas démarrer : clé API absente, par exemple."""


@dataclass
class Reply:
    """Ce que la page affiche pour une question."""
    question: str
    answer: str
    version: str | None                                       # None : plusieurs versions
    sources: list[dict] = field(default_factory=list)          # sources citées
    steps: list[str] = field(default_factory=list)             # étapes suivies par l'agent
    invalid_citations: list[int] = field(default_factory=list)
    seconds: float | None = None                               # durée de la réponse


def to_reply(question: str, state: dict) -> Reply:
    """Extrait du résultat de l'agent ce qui sert à l'affichage."""
    return Reply(
        question=question,
        answer=state.get("answer", ""),
        version=state.get("version"),
        sources=state.get("citations", []),
        steps=state.get("steps", []),
        invalid_citations=state.get("invalid_citations", []),
    )


def link_citations(text: str, sources: list[dict]) -> str:
    """Rend chaque citation [n] cliquable, vers la page de la doc qu'elle désigne.

    Le code (entre ``` ou entre `) est laissé tel quel, pour ne pas toucher à
    `records[0]`. Un numéro sans source correspondante reste du texte simple.
    """
    urls = {source["number"]: source["url"] for source in sources}

    def link(match: re.Match) -> str:
        number = int(match.group(1))
        return f"[\\[{number}\\]]({urls[number]})" if number in urls else match.group(0)

    pieces = re.split(r"(```.*?```|`[^`\n]*`)", text, flags=re.DOTALL)
    return "".join(
        piece if piece.startswith("`") else re.sub(r"\[(\d+)\]", link, piece)
        for piece in pieces
    )


def missing_data() -> str | None:
    """Indique ce qu'il faut construire avant de lancer l'interface, s'il manque quelque chose."""
    for version in config.VERSIONS:
        if not (config.PROCESSED_DIR / f"chunks_{version}.jsonl").exists():
            return "python -m odoo_assistant.ingestion.pipeline"
    if not (config.INDEX_DIR / "chroma.sqlite3").exists():
        return "python -m odoo_assistant.rag.index"
    return None


class AssistantSession:
    """Garde l'agent ouvert et lui transmet les questions de la page."""

    def __init__(self, assistant=None):
        if assistant is None:
            try:
                llm = get_llm()  # vérifie la clé API avant de lancer quoi que ce soit
            except SystemExit as error:
                raise ConfigError(str(error)) from None
            assistant = Assistant(llm=llm)
        self.assistant = assistant
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
        self._stop: asyncio.Event | None = None
        self._start_error: BaseException | None = None

        # Une tâche unique ouvre la connexion MCP et la garde jusqu'à close() :
        # la bibliothèque MCP exige qu'elle soit ouverte et fermée par la même tâche.
        ready = threading.Event()
        self._holder = asyncio.run_coroutine_threadsafe(self._hold(ready), self.loop)
        if not ready.wait(START_TIMEOUT):
            self._holder.cancel()
            self._stop_loop()
            raise ConfigError("Le serveur MCP n'a pas démarré à temps.")
        if self._start_error is not None:
            self._stop_loop()  # libère la boucle : la page peut retenter plus tard
            raise self._start_error  # relève l'erreur survenue au démarrage

    async def _hold(self, ready: threading.Event) -> None:
        """Ouvre l'agent (et donc le serveur MCP), puis attend la demande de fermeture."""
        self._stop = asyncio.Event()
        try:
            async with self.assistant:
                ready.set()
                await self._stop.wait()
        except BaseException as error:
            # Noté avant de débloquer le constructeur : il le lira dès son réveil.
            if not ready.is_set():
                self._start_error = error
            raise
        finally:
            ready.set()  # débloque le constructeur, même si le démarrage a échoué

    def _run(self, coroutine, timeout: float | None = None):
        """Exécute une tâche asynchrone dans la boucle de l'agent et attend son résultat."""
        return asyncio.run_coroutine_threadsafe(coroutine, self.loop).result(timeout)

    def ask(self, question: str, version: str | None = None) -> Reply:
        """Pose une question ; `version=None` laisse l'agent la lire dans la question."""
        start = time.perf_counter()
        state = self._run(self.assistant.ask(question, version), timeout=ANSWER_TIMEOUT)
        reply = to_reply(question, state)
        reply.seconds = time.perf_counter() - start
        return reply

    def close(self) -> None:
        """Ferme la connexion au serveur MCP et arrête la boucle."""
        self.loop.call_soon_threadsafe(self._stop.set)
        self._holder.result(timeout=10)
        self._stop_loop()

    def _stop_loop(self) -> None:
        """Arrête la boucle d'événements et son fil d'exécution, puis la ferme."""
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(timeout=5)
        if not self.thread.is_alive():
            self.loop.close()
