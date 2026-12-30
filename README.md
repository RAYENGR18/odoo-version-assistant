# Assistant Odoo multi-versions

Un assistant qui répond aux questions sur **Odoo 18.0 et 19.0** en s'appuyant uniquement sur la documentation officielle. Chaque réponse cite les sections utilisées, avec un lien vers la page d'origine, pour que l'on puisse vérifier par soi-même. On peut lui écrire en français ou en anglais.

La documentation d'Odoo existe en plusieurs versions qui se ressemblent beaucoup. On lit facilement une page de la 18.0 alors qu'on travaille sur la 19.0, et il est difficile de savoir ce qui a changé entre les deux. L'assistant sait donc aussi **comparer les deux versions** et **aider à comprendre une erreur**.

Projet réalisé par Chedi Trabelsi et Rayen Gragba dans le cadre du cours *AI Engineering*.

---

## Ce que contient le projet

| Brique | Ce qu'elle fait | Où |
|---|---|---|
| Ingestion | Télécharge la doc des deux versions, lit les fichiers `.rst`, les découpe en passages avec leurs métadonnées (version, page, section, lien) | `src/odoo_assistant/ingestion/` |
| RAG | Index vectoriel Chroma, recherche hybride (sens + mots-clés, fusion RRF), réponse citée et vérification des citations | `src/odoo_assistant/rag/` |
| Outils MCP | Un serveur MCP qui expose trois outils : `search_docs`, `compare_versions`, `find_troubleshooting` | `src/odoo_assistant/tools/` |
| Agent | Un graphe LangGraph qui choisit l'outil, rédige la réponse et relit ses citations | `src/odoo_assistant/agent/` |
| Interface web | Une page Streamlit en français et en anglais, avec sources cliquables | `src/odoo_assistant/web/` |
| Benchmark | 50 questions de test, évaluation de la recherche et des réponses de l'agent | `src/odoo_assistant/benchmark/`, `reports/benchmark/` |

### Le chemin d'une question

```
question ──► understand ──► decide ──► act ──► respond ──► verify ──► réponse citée
                              ▲         │         ▲          │
                              └─────────┘         └──────────┘
                     (au plus 2 tours d'outils)   (une réécriture si une
                                                   citation ne correspond à rien)
```

1. **understand** repère la version visée (18.0, 19.0 ou les deux) et reformule la question en anglais, la langue de la doc.
2. **decide** laisse le modèle choisir l'outil MCP le plus adapté.
3. **act** appelle l'outil sur le serveur MCP et récupère les passages.
4. **respond** rédige la réponse dans la langue de la question, en citant les passages par leur numéro `[1]`, `[2]`…
5. **verify** contrôle que chaque numéro cité correspond bien à une source. Sinon, la réponse est réécrite une fois.

---

## Installation

Il faut Python 3.10 ou plus récent (nous avons travaillé avec Python 3.11) et git.

```bash
git clone https://github.com/RAYENGR18/odoo-version-assistant.git
cd odoo-version-assistant

python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux / macOS

pip install -r requirements.txt
pip install -e .
```

`pip install -e .` installe le projet lui-même : c'est ce qui permet de lancer les commandes `python -m odoo_assistant...` ci-dessous.

### Clé du modèle de langage

Créez un fichier `.env` à la racine du projet. Il est ignoré par git : la clé ne part jamais sur GitHub.

```
LLM_PROVIDER=groq
LLM_MODEL=qwen/qwen3.8-27b
GROQ_API_KEY=votre_clé
```

Une clé Groq gratuite se crée sur [console.groq.com](https://console.groq.com). Le fournisseur se change ici sans toucher au code : avec `LLM_PROVIDER=anthropic`, `LLM_MODEL=claude-haiku-5-5` et `ANTHROPIC_API_KEY=...`, le même projet fonctionne avec Claude.

---

## Préparer les données

Les données ne sont pas dans le dépôt : elles se reconstruisent avec trois commandes, à lancer une fois dans l'ordre.

```bash
python -m odoo_assistant.ingestion.download   # copie la doc officielle (fichiers .rst seulement)
python -m odoo_assistant.ingestion.pipeline   # découpe en passages -> data/processed/
python -m odoo_assistant.rag.index            # calcule les vecteurs -> data/index/
```

On obtient 3 608 passages pour les deux versions. Relancer ces commandes ne retraite que ce qui a changé : chaque fichier et chaque passage garde une empreinte (hash), et seuls les éléments nouveaux ou modifiés sont recalculés. `--force` (pipeline) et `--reset` (index) permettent de tout refaire.

---

## Utilisation

**Interface web**, à lancer depuis la racine du projet pour que le thème soit pris en compte :

```bash
streamlit run src/odoo_assistant/web/app.py
```

La page s'ouvre dans le navigateur. On peut choisir la version ou la laisser détecter dans la question, et afficher le raisonnement de l'agent.

**Agent dans le terminal :**

```bash
python -m odoo_assistant.agent.run "Qu'est-ce qui a changé dans l'API externe entre Odoo 18 et 19 ?"
```

**RAG simple, sans agent :**

```bash
python -m odoo_assistant.rag.answer "comment définir un champ calculé ?" --version 19.0
```

**Serveur MCP et client de démonstration :** le client lance le serveur, liste ses outils puis les appelle un par un.

```bash
python -m odoo_assistant.tools.client_demo
```

Le serveur seul se lance avec `python -m odoo_assistant.tools.server`. N'importe quel client MCP peut alors s'y connecter.

---

## Évaluation

Le jeu de test (`data/eval/questions.jsonl`) contient **50 questions écrites à la main** : 30 de recherche, 10 de comparaison entre versions et 10 de dépannage, dont 13 en français. Chacune est accompagnée des sections de la doc qui contiennent la bonne réponse.

```bash
python -m odoo_assistant.benchmark.dataset                 # vérifie que chaque référence existe
python -m odoo_assistant.benchmark.retrieval               # recherche : Recall@k et MRR
python -m odoo_assistant.benchmark.sections                # expérience : un résultat par section
python -m odoo_assistant.benchmark.generation --limit 3    # agent complet, sur 3 questions pour essayer
```

**Recherche.** La méthode hybride donne les meilleurs résultats : la bonne section arrive dans les 5 premiers résultats pour 47 questions sur 50, et dans les 10 premiers pour toutes.

| Méthode | Recall@1 | Recall@5 | Recall@10 | MRR |
|---|---|---|---|---|
| BM25 (mots-clés) | 0,50 | 0,90 | 0,94 | 0,653 |
| Dense (embeddings) | 0,52 | 0,88 | 0,94 | 0,680 |
| **Hybride (RRF)** | **0,54** | **0,94** | **1,00** | **0,716** |

**Agent complet.** Sur les 50 questions, l'agent n'a cité aucune source inexistante et a choisi le bon outil du premier coup 45 fois. La médiane du temps de réponse est de 4,2 secondes. Son point faible : les questions de comparaison, où il commence parfois par une simple recherche au lieu de comparer les deux versions.

Le détail des résultats, les limites de l'évaluation et les pistes d'amélioration sont dans [`reports/benchmark/RAPPORT.md`](reports/benchmark/RAPPORT.md).

---

## Tests

```bash
pytest
```

Les 83 tests utilisent de faux modèles de langage et un faux agent : ils tournent en quelques secondes, sans clé API ni connexion.

---

## Organisation du code

```
src/odoo_assistant/
├── config.py            réglages centraux (versions, dossiers, taille des passages, modèle)
├── ingestion/           download.py, rst_parser.py, chunker.py, pipeline.py
├── rag/                 embeddings.py, documents.py, index.py, search.py, llm.py, answer.py
├── tools/               docs.py (les 3 outils), server.py (serveur MCP), client_demo.py
├── agent/               state.py, mcp_tools.py, nodes.py, graph.py, run.py
├── web/                 session.py, texts.py, ui.py, app.py
└── benchmark/           dataset.py, metrics.py, retrieval.py, sections.py,
                         judge.py, scoring.py, generation.py, report.py, settings.py
data/eval/               les 50 questions du benchmark
reports/benchmark/       résultats et rapport du benchmark
tests/                   tests automatisés (pytest)
```

---

## Quelques choix techniques

- **Passages de 1 800 caractères au plus.** Le modèle d'embedding ne lit que 512 tokens ; 1 800 caractères font environ 450 tokens, donc tout le passage est pris en compte.
- **Modèle d'embedding local** (`BAAI/bge-small-en-v1.5`, via fastembed). Il tourne sur le processeur, sans GPU ni clé, et la documentation ne quitte pas la machine.
- **Recherche hybride.** La recherche par le sens retrouve les reformulations ; BM25 retrouve les noms exacts (`ir.cron`, `@api.depends`…). La fusion RRF combine les deux classements sans avoir à comparer des scores de natures différentes.
- **Reformulation en anglais.** La doc et le modèle d'embedding sont en anglais. Pour les questions en français, le benchmark montre que cette étape fait passer le MRR de 0,39 à 0,64.
- **Comparaison des versions.** `compare_versions` classe chaque section en ajoutée, supprimée, modifiée, inchangée ou déplacée. Une page renommée n'est donc pas comptée comme supprimée.

## Limites connues

- Seules les parties *developer* et *administration* de la documentation sont indexées : la doc utilisateur des applications n'y est pas.
- Les questions de comparaison restent la partie la moins fiable de l'agent.
- Avec l'offre gratuite de Groq, le nombre de requêtes par jour est limité.
