"""Interface web de l'assistant : une page de discussion.

    streamlit run src/odoo_assistant/web/app.py

À lancer depuis la racine du projet, pour que le thème de .streamlit/config.toml
soit pris en compte. On pose une question sur Odoo, en français ou en anglais ;
l'agent répond en citant les sections de la documentation utilisées.
Ce fichier décrit l'enchaînement de la page ; l'affichage est dans ui.py et les
textes (français et anglais) dans texts.py.
"""
import streamlit as st

from odoo_assistant import config
from odoo_assistant.web import ui
from odoo_assistant.web.session import AssistantSession, ConfigError, Reply, missing_data
from odoo_assistant.web.texts import TEXTS

LANGUAGES = {"fr": "Français", "en": "English"}
USER_AVATAR = ":material/person:"
ASSISTANT_AVATAR = ":material/menu_book:"


@st.cache_resource(show_spinner=False)
def get_session() -> AssistantSession:
    """Une seule session pour toute l'application : l'agent reste ouvert entre les questions."""
    return AssistantSession()


@st.cache_data(show_spinner=False)
def count_passages() -> int:
    """Nombre de passages découpés dans la documentation, toutes versions confondues."""
    total = 0
    for version in config.VERSIONS:
        path = config.PROCESSED_DIR / f"chunks_{version}.jsonl"
        with path.open(encoding="utf-8") as file:
            total += sum(1 for _ in file)
    return total


def pick_example(question: str) -> None:
    """Appelée au clic sur une carte d'exemple, avant que la page ne se redessine."""
    st.session_state["pending"] = question


def new_conversation() -> None:
    st.session_state["history"] = []
    st.session_state.pop("pending", None)


st.set_page_config(page_title=TEXTS["fr"]["app_title"], page_icon=":material/menu_book:")
ui.inject_style()

# --- Barre latérale : langue, version, mode démonstration -------------------------
lang = st.session_state.get("lang") or "fr"
t = TEXTS[lang]
with st.sidebar:
    ui.sidebar_brand(t)
    st.divider()
    lang = st.segmented_control(t["language"], list(LANGUAGES), key="lang", default="fr",
                                format_func=LANGUAGES.get) or "fr"
    t = TEXTS[lang]
    choice = st.segmented_control(
        t["version"], ["auto", *config.VERSIONS], key="version_choice", default="auto",
        format_func=lambda v: t["version_auto"] if v == "auto" else v, help=t["version_help"],
    ) or "auto"
    show_steps = st.toggle(t["demo_mode"], value=True)
    st.button(t["new_chat"], icon=":material/add:", width="stretch", on_click=new_conversation)
    st.divider()
    st.caption(t["disclaimer"])

# --- Vérifications avant de discuter ------------------------------------------------
command = missing_data()
if command:
    st.error(t["data_missing"].format(command=command), icon=":material/database_off:")
    st.stop()

try:
    with st.spinner(t["starting"]):
        session = get_session()
except ConfigError as error:
    st.error(str(error), icon=":material/key_off:")
    st.stop()

# --- Discussion ---------------------------------------------------------------------
typed = st.chat_input(t["input"])
question = typed or st.session_state.pop("pending", None)
history: list[Reply] = st.session_state.setdefault("history", [])

if not history and not question:
    ui.hero(t, count_passages(), len(config.VERSIONS))
    ui.welcome_cards(t, pick_example)

for reply in history:
    with st.chat_message("user", avatar=USER_AVATAR):
        st.markdown(reply.question)
    with st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
        ui.show_reply(reply, t, show_steps)

if question:
    with st.chat_message("user", avatar=USER_AVATAR):
        st.markdown(question)
    with st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
        failure = None
        with st.spinner(t["thinking"]):
            try:
                reply = session.ask(question, None if choice == "auto" else choice)
            except Exception as error:  # API sans crédit, délai dépassé...
                failure = error
        if failure is not None:
            st.error(ui.friendly_error(failure, t), icon=":material/error:")
            with st.expander(t["error_details"]):
                st.code(str(failure), language=None, wrap_lines=True)
            st.stop()
        ui.show_reply(reply, t, show_steps)
    history.append(reply)
