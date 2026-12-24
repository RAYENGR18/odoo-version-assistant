"""Éléments visuels de la page : style, accueil, cartes de sources, étapes de l'agent.

Les fonctions qui fabriquent du HTML échappent tout texte venu de la documentation
(html.escape) : un titre de section ne peut donc pas injecter de code dans la page.
"""
import html
import re
from concurrent.futures import TimeoutError as FutureTimeout

import streamlit as st

from odoo_assistant.web.session import Reply, link_citations

TOOLS = ["search_docs", "compare_versions", "find_troubleshooting"]

# Couleurs : violet Odoo #714B67, bleu canard #017E84 (voir aussi .streamlit/config.toml).
CSS = """<style>
.oa-eyebrow {color:#017E84; font-size:.78rem; font-weight:600; letter-spacing:.05em;
  text-transform:uppercase; margin-bottom:.3rem;}
.oa-hero h1 {font-size:1.85rem; font-weight:650; line-height:1.25; margin:0 0 .5rem; padding:0;}
.oa-hero p {color:#6B6370; margin:0;}
.oa-metrics {display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:.75rem;
  margin:1.25rem 0 1.5rem;}
.oa-metric {background:#F6F3F5; border-radius:.5rem; padding:.7rem 1rem;}
.oa-metric span {display:block; color:#6B6370; font-size:.8rem;}
.oa-metric strong {font-size:1.45rem; font-weight:650; color:#714B67;}
.oa-sources {display:grid; grid-template-columns:repeat(auto-fill,minmax(14rem,1fr));
  gap:.5rem; margin:.25rem 0;}
.oa-source {display:block; border:1px solid #E6DFE4; border-radius:.5rem; padding:.5rem .75rem;
  text-decoration:none !important; color:inherit !important; transition:border-color .15s;}
.oa-source:hover {border-color:#714B67;}
.oa-num {color:#714B67; font-weight:650; margin-right:.35rem;}
.oa-title {font-weight:500;}
.oa-badge {display:inline-block; background:#E3F1F2; color:#015A5E; font-size:.72rem;
  font-weight:600; border-radius:.3rem; padding:0 .35rem; margin-left:.4rem;}
.oa-path {display:block; color:#8A8290; font-size:.78rem; margin-top:.15rem;}
.oa-label {font-size:.8rem; font-weight:600; color:#6B6370; margin:.75rem 0 .1rem;}
.oa-meta {color:#8A8290; font-size:.8rem; margin-top:.4rem;}
.oa-steps {list-style:none; margin:0; padding:0;}
.oa-steps li {position:relative; margin:0; padding:0 0 .6rem 1.4rem;}
.oa-steps li:last-child {padding-bottom:0;}
.oa-steps li::before {content:""; position:absolute; left:0; top:.4rem; width:.6rem;
  height:.6rem; border-radius:50%; background:#714B67;}
.oa-steps li:not(:last-child)::after {content:""; position:absolute; left:.25rem; top:1.1rem;
  bottom:.1rem; width:2px; background:#E6DFE4;}
.oa-steps b {font-weight:600; margin-right:.4rem;}
.oa-steps span {color:#6B6370; font-size:.85rem;}
.oa-brand {font-weight:650; font-size:1.05rem; color:#714B67; margin-bottom:.1rem;}
.oa-tagline {color:#6B6370; font-size:.82rem;}
.stMarkdown p code, .stMarkdown li code {color:#714B67; background:#F6F3F5;}
[class*="st-key-card_"] button {justify-content:flex-start; padding-left:0; color:#017E84;}
[class*="st-key-card_"] button p {text-align:left;}
[class*="st-key-card_"] button:hover {color:#714B67;}
</style>"""


def inject_style() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def html_block(content: str) -> None:
    st.markdown(content, unsafe_allow_html=True)


def doc_path(url: str) -> str:
    """'…/documentation/18.0/developer/reference/orm.html' -> 'developer › reference › orm'."""
    match = re.search(r"/documentation/[^/]+/(.+?)\.html", url)
    return " › ".join(match.group(1).split("/")) if match else ""


def safe_url(url: str) -> str:
    return html.escape(url, quote=True) if url.startswith(("https://", "http://")) else "#"


def source_cards(sources: list[dict]) -> str:
    """Une carte cliquable par source : numéro, section, version, chemin de la page."""
    cards = [
        f'<a class="oa-source" href="{safe_url(s["url"])}" target="_blank" rel="noopener">'
        f'<span class="oa-num">[{int(s["number"])}]</span>'
        f'<span class="oa-title">{html.escape(s["section"])}</span>'
        f'<span class="oa-badge">{html.escape(s["version"])}</span>'
        f'<span class="oa-path">{html.escape(doc_path(s["url"]))}</span></a>'
        for s in sources
    ]
    return '<div class="oa-sources">' + "".join(cards) + "</div>"


def parse_step(step: str) -> tuple[str, str]:
    """'agir : search_docs -> 3 sources' -> ('agir', 'search_docs → 3 sources')."""
    label, _, detail = step.partition(" : ")
    return label.strip(), detail.strip().replace("->", "→")


def steps_html(steps: list[str], t: dict) -> str:
    """Les étapes de l'agent sous forme de frise verticale."""
    items = []
    for step in steps:
        label, detail = parse_step(step)
        name = t.get(f"step_{label}", label)
        items.append(f"<li><b>{html.escape(name)}</b><span>{html.escape(detail)}</span></li>")
    return '<ul class="oa-steps">' + "".join(items) + "</ul>"


def meta_line(reply: Reply, t: dict) -> str:
    """Ligne discrète sous la réponse : version consultée, nombre de sources, durée."""
    parts = [t["consulted"].format(version=reply.version or t["all_versions"])]
    if reply.sources:
        count = len(reply.sources)
        parts.append(t["one_source"] if count == 1 else t["n_sources"].format(count=count))
    if reply.seconds is not None:
        parts.append(t["seconds"].format(seconds=f"{reply.seconds:.1f}"))
    return " · ".join(parts)


def friendly_error(error: Exception, t: dict) -> str:
    """Traduit une erreur technique en une phrase que l'utilisateur comprend."""
    text = str(error).lower()
    if isinstance(error, (FutureTimeout, TimeoutError)):
        return t["error_timeout"]
    if "credit balance" in text:
        return t["error_credit"]
    if "authentication" in text or "api key" in text or "api-key" in text:
        return t["error_key"]
    return t["error_generic"]


def sidebar_brand(t: dict) -> None:
    html_block(f'<div class="oa-brand">{t["app_title"]}</div>'
               f'<div class="oa-tagline">{t["tagline"]}</div>')


def hero(t: dict, passages: int, versions: int) -> None:
    """Accueil : titre, phrase d'explication et trois chiffres réels."""
    number = f"{passages:,}".replace(",", "\u202f")
    html_block(
        f'<div class="oa-hero"><div class="oa-eyebrow">{t["tagline"]}</div>'
        f'<h1>{t["hero_title"]}</h1><p>{t["hero_text"]}</p></div>'
        '<div class="oa-metrics">'
        f'<div class="oa-metric"><span>{t["metric_passages"]}</span><strong>{number}</strong></div>'
        f'<div class="oa-metric"><span>{t["metric_versions"]}</span><strong>{versions}</strong></div>'
        f'<div class="oa-metric"><span>{t["metric_tools"]}</span><strong>{len(TOOLS)}</strong></div>'
        "</div>"
    )


def welcome_cards(t: dict, on_pick) -> None:
    """Trois cartes, une par outil de l'agent, chacune avec une question d'exemple."""
    cards = [("search", ":material/search:"), ("compare", ":material/compare_arrows:"),
             ("fix", ":material/build:")]
    for column, (name, icon) in zip(st.columns(3), cards):
        with column.container(border=True):
            st.markdown(f"**{icon} {t[f'card_{name}']}**")
            st.caption(t[f"card_{name}_text"])
            example = t[f"card_{name}_example"]
            st.button(example, key=f"card_{name}", type="tertiary",
                      on_click=on_pick, args=(example,))


def show_reply(reply: Reply, t: dict, show_steps: bool) -> None:
    """Affiche une réponse : texte cité, cartes de sources, ligne d'infos, étapes."""
    st.markdown(link_citations(reply.answer, reply.sources))
    if reply.sources:
        html_block(f'<div class="oa-label">{t["sources"]}</div>' + source_cards(reply.sources))
    else:
        st.warning(t["no_source"], icon=":material/warning:")
    if reply.invalid_citations:
        numbers = ", ".join(str(n) for n in reply.invalid_citations)
        st.warning(t["bad_citations"].format(numbers=numbers), icon=":material/warning:")
    html_block(f'<div class="oa-meta">{html.escape(meta_line(reply, t))}</div>')
    if show_steps and reply.steps:
        with st.expander(t["steps_title"], icon=":material/account_tree:"):
            html_block(steps_html(reply.steps, t))
