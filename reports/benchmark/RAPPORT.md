# Benchmark de l'assistant Odoo 18 / 19

Ce document résume l'évaluation de l'assistant : la qualité de la recherche
dans la documentation, puis la qualité des réponses de l'agent complet. Les
tableaux détaillés sont dans les fichiers voisins (`retrieval.md`,
`generation.md`, `sections.md`), avec leurs données brutes en JSON.

## 1. Jeu d'évaluation

`data/eval/questions.jsonl` : **50 questions**, écrites à la main et réparties ainsi.

| Type | Questions | Outil attendu |
|---|---|---|
| Recherche (une version) | 30 (15 en 18.0, 15 en 19.0) | `search_docs` |
| Comparaison 18.0 → 19.0 | 10 | `compare_versions` |
| Dépannage | 10 (5 en 18.0, 5 en 19.0) | `find_troubleshooting` |

- 13 questions sont en français, 37 en anglais. Chaque question a une
  traduction anglaise (`query_en`) pour mesurer la recherche seule.
- Chaque question a **une ou plusieurs sections de référence** (73 au total) et
  une courte réponse de référence.
- Une réponse de recherche est correcte si l'un des résultats appartient à une
  section de référence (clé : version, page, chemin de section). Un document
  long est découpé en plusieurs morceaux ; compter au niveau de la section
  évite de pénaliser le choix d'un morceau plutôt qu'un autre.
- `python -m odoo_assistant.benchmark.dataset` vérifie que chaque référence
  existe bien dans les données indexées : les 73 existent.

## 2. Recherche

`python -m odoo_assistant.benchmark.retrieval` (environ 5 s, sans modèle de langage).

| Mode | Recall@1 | Recall@3 | Recall@5 | Recall@10 | MRR |
|---|---|---|---|---|---|
| bm25 (mots-clés) | 0,50 | 0,82 | 0,90 | 0,94 | 0,653 |
| dense (embeddings) | 0,52 | 0,82 | 0,88 | 0,94 | 0,680 |
| **hybrid (fusion RRF)** | **0,54** | **0,88** | **0,94** | **1,00** | **0,716** |

- **La fusion hybride est la meilleure sur toutes les mesures.** Elle trouve
  une bonne section dans le top 5 pour 94 % des questions, et dans le top 10
  pour toutes.
- **Par type (hybrid)** : dépannage MRR 0,900, comparaison 0,717, recherche
  0,655. Les questions de recherche sont les plus variées et les plus difficiles.
- **Questions en français** (13) : avec la requête anglaise, MRR hybrid 0,641 ;
  avec la question française brute, 0,393 (et 0,139 en bm25). La documentation
  et le modèle d'embedding sont en anglais : **l'étape de reformulation en
  anglais de l'agent est indispensable** pour les utilisateurs francophones.

### Expérience : un résultat par section

`python -m odoo_assistant.benchmark.sections`

Plusieurs morceaux d'une même section peuvent occuper plusieurs places du
top 5. On a mesuré l'effet de ne garder que le premier morceau de chaque section.

| Mode | Sections distinctes dans le top 5 : avant → après | MRR : avant → après |
|---|---|---|
| bm25 | 4,71 → 5 | 0,653 → 0,654 |
| dense | 4,49 → 5 | 0,680 → 0,689 |
| hybrid | 4,67 → 5 | 0,716 → 0,718 |

Les doublons occupent en moyenne un tiers de place sur 5 ; les retirer ne
change presque pas le classement de la bonne section. **On garde la recherche
telle quelle** ; le regroupement reste une piste si l'on veut donner à l'agent
des sources plus variées.

## 3. Réponses de l'agent

`python -m odoo_assistant.benchmark.generation`

Chaque question est posée à l'**agent complet** (graphe LangGraph et outils
MCP) telle qu'un utilisateur l'écrirait : l'agent doit lui-même deviner la
version, choisir l'outil et citer ses sources.

- Modèle de l'agent : `qwen/qwen3.8-27b` (Groq).
- Juge : `openai/gpt-oss-20b` (Groq), **d'une autre famille que le modèle
  évalué** pour éviter qu'un modèle note ses propres réponses. Il suit une
  grille fixe de 1 à 5 et justifie chaque note :
  - *fidélité* : la réponse ne dit-elle que ce que disent les sources ?
  - *justesse* : donne-t-elle les points clés de la réponse de référence ?

| Groupe | n | Bon 1er outil | Outil attendu appelé | Appel d'outil rejeté puis réessayé | Citations valides | Cite une référence | Fidélité /5 | Justesse /5 |
|---|---|---|---|---|---|---|---|---|
| **Total** | 50 | 0,90 | 0,92 | 0,16 | 1,00 | 0,96 | 4,52 | 4,78 |
| Recherche | 30 | 1,00 | 1,00 | 0,10 | 1,00 | 1,00 | 4,50 | 4,90 |
| Comparaison | 10 | **0,50** | 0,60 | 0,30 | 1,00 | 0,80 | 4,50 | 4,30 |
| Dépannage | 10 | 1,00 | 1,00 | 0,20 | 1,00 | 1,00 | 4,60 | 4,90 |

**Temps de réponse** : médiane **4,2 s**, maximum 7,4 s (37 mesures propres, voir
les limites).

### Ce qui marche
- Toutes les questions ont une réponse.
- **Aucune citation inventée** : chaque numéro de source cité existe.
- En recherche et en dépannage, l'agent choisit toujours le bon outil et cite
  une section de référence.

### Ce qui marche moins : les comparaisons
- **Choix de l'outil** : une fois sur deux, l'agent commence par `search_docs`
  ou `find_troubleshooting` au lieu de `compare_versions` (C-04, C-07, C-08,
  C-09, C-10). Il retrouve souvent la bonne réponse en cherchant dans chaque
  version, mais pas toujours (C-04 ne cite aucune référence).
- **C-06, « What ORM changes were introduced in Odoo 19? »** (1/5, 1/5) :
  `compare_versions` a renvoyé des sections *inchangées* entre les versions,
  et pas la section « Changelog > Odoo version 19.0 ». L'agent a conclu
  « aucun changement de l'ORM », ce qui est faux. **L'absence de preuve est
  prise pour une preuve d'absence.**
- **C-05** (justesse 3/5) : réponse correcte mais incomplète (la nouvelle
  sous-commande `forcedemo` manque).

### Appels d'outil rejetés
Dans 16 % des questions, le fournisseur a refusé un appel d'outil mal écrit par
le modèle (par exemple `searchdocs` au lieu de `search_docs`). Le benchmark
réessaie et compte ces rejets ; le nouvel essai a toujours réussi.

## 4. Limites

- **Le juge est un modèle plus petit** (20 milliards de paramètres) que le
  modèle évalué. `gpt-oss-120b` était prévu, mais il était bloqué sur le compte
  gratuit. Ses justifications ont été relues sur plusieurs exemples : il
  repère des affirmations précises absentes des sources (R18-01, 4/5).
  Mais il se trompe parfois : pour **D-07**, il met 2/5 en fidélité en
  comparant la réponse au corrigé au lieu des sources, tout en donnant 5/5 en
  justesse. Les moyennes du juge sont donc à lire avec ses justifications.
  Les mesures automatiques (outil, citations, référence citée) ne dépendent pas
  du juge.
- **Une seule exécution par question** : les réponses d'un modèle de langage
  varient d'une exécution à l'autre ; les écarts de quelques centièmes ne sont
  pas significatifs.
- **Quota gratuit du fournisseur** (100 requêtes par jour) : les réponses ont été
  obtenues en plusieurs jours, avec le même modèle. Les réponses sont gardées
  en cache, donc aucune n'a été générée deux fois.
- **Temps de réponse** : les 13 premières mesures (R18-03, R18-06 à R19-02)
  incluaient les attentes du client du fournisseur après une limite de requêtes
  (médiane 39 s). Le programme a été corrigé pour mesurer hors de ces attentes ;
  ces 13 mesures sont écartées du temps médian.
- **Question R18-08** : ses sections de référence ont été complétées après
  avoir vu les résultats de la recherche (des sections du tutoriel répondent
  aussi à la question). Avant cette correction, le MRR hybrid était 0,706.
- Le tout premier essai de R18-01 a été rejeté avant que le benchmark ne
  compte ces rejets : ce rejet n'apparaît pas dans les chiffres.
- Environnement de mesure : macOS, Python 3.14 (le projet vise Python 3.11).

## 5. Pistes d'amélioration

1. **Comparaisons** : quand la question porte sur ce qui a changé, inclure
   les sections « Changelog » de la version visée dans les résultats de
   `compare_versions`, et demander à l'agent de ne pas conclure à l'absence
   de changement sans source qui le dise.
2. **Choix de l'outil** : préciser dans la description de `compare_versions`
   qu'il sert à toute question qui cite deux versions.
3. **Français** : garder la reformulation en anglais, qui fait passer le MRR
   de 0,39 à 0,64.

## Reproduire

```bash
python -m odoo_assistant.benchmark.dataset     # vérifie le jeu d'évaluation
python -m odoo_assistant.benchmark.retrieval   # recherche : Recall@k, MRR
python -m odoo_assistant.benchmark.sections    # expérience : un résultat par section
python -m odoo_assistant.benchmark.generation  # réponses de l'agent (clé API nécessaire)
python -m pytest tests/                        # tests
```

Le juge se choisit avec `BENCHMARK_JUDGE_MODEL` dans `.env` (par défaut : le
modèle de l'agent).
