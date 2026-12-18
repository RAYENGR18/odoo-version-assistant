# Évaluation de la recherche

Date : 2026-12-18. 50 questions. Une réponse est correcte si l'un des résultats appartient à une section de référence. Requête : version anglaise de la question (`query_en`).

## Résultats globaux

| Mode | n | Recall@1 | Recall@3 | Recall@5 | Recall@10 | MRR |
|---|---|---|---|---|---|---|
| hybrid | 50 | 0.540 | 0.880 | 0.940 | 1.000 | 0.716 |
| dense | 50 | 0.520 | 0.820 | 0.880 | 0.940 | 0.680 |
| bm25 | 50 | 0.500 | 0.820 | 0.900 | 0.940 | 0.653 |

## Par version visée

| Version | Mode | n | Recall@1 | Recall@3 | Recall@5 | Recall@10 | MRR |
|---|---|---|---|---|---|---|---|
| 18.0 | hybrid | 20 | 0.450 | 0.900 | 0.950 | 1.000 | 0.688 |
| 18.0 | dense | 20 | 0.400 | 0.850 | 0.900 | 1.000 | 0.627 |
| 18.0 | bm25 | 20 | 0.450 | 0.800 | 0.900 | 0.950 | 0.645 |
| 19.0 | hybrid | 20 | 0.650 | 0.800 | 0.900 | 1.000 | 0.745 |
| 19.0 | dense | 20 | 0.650 | 0.800 | 0.900 | 0.950 | 0.756 |
| 19.0 | bm25 | 20 | 0.550 | 0.850 | 0.850 | 0.900 | 0.665 |
| both | hybrid | 10 | 0.500 | 1.000 | 1.000 | 1.000 | 0.717 |
| both | dense | 10 | 0.500 | 0.800 | 0.800 | 0.800 | 0.633 |
| both | bm25 | 10 | 0.500 | 0.800 | 1.000 | 1.000 | 0.645 |

## Par type de question

| Type | Mode | n | Recall@1 | Recall@3 | Recall@5 | Recall@10 | MRR |
|---|---|---|---|---|---|---|---|
| comparaison | hybrid | 10 | 0.500 | 1.000 | 1.000 | 1.000 | 0.717 |
| comparaison | dense | 10 | 0.500 | 0.800 | 0.800 | 0.800 | 0.633 |
| comparaison | bm25 | 10 | 0.500 | 0.800 | 1.000 | 1.000 | 0.645 |
| depannage | hybrid | 10 | 0.800 | 1.000 | 1.000 | 1.000 | 0.900 |
| depannage | dense | 10 | 0.600 | 1.000 | 1.000 | 1.000 | 0.783 |
| depannage | bm25 | 10 | 0.800 | 1.000 | 1.000 | 1.000 | 0.883 |
| recherche | hybrid | 30 | 0.467 | 0.800 | 0.900 | 1.000 | 0.655 |
| recherche | dense | 30 | 0.500 | 0.767 | 0.867 | 0.967 | 0.661 |
| recherche | bm25 | 30 | 0.400 | 0.767 | 0.833 | 0.900 | 0.578 |

## Questions en français : requête anglaise ou question brute

Le modèle d'embedding et la documentation sont en anglais. Ce tableau compare, sur les questions françaises, la requête anglaise à la question telle qu'écrite.

| Requête | Mode | n | Recall@1 | Recall@3 | Recall@5 | Recall@10 | MRR |
|---|---|---|---|---|---|---|---|
| anglaise | hybrid | 13 | 0.385 | 0.846 | 0.846 | 1.000 | 0.641 |
| anglaise | dense | 13 | 0.538 | 0.923 | 0.923 | 0.923 | 0.718 |
| anglaise | bm25 | 13 | 0.462 | 0.769 | 0.846 | 0.846 | 0.596 |
| brute | hybrid | 13 | 0.308 | 0.385 | 0.538 | 0.615 | 0.393 |
| brute | dense | 13 | 0.308 | 0.462 | 0.538 | 0.615 | 0.400 |
| brute | bm25 | 13 | 0.077 | 0.154 | 0.231 | 0.385 | 0.139 |

## Questions sans bonne section dans le top 10 (mode hybrid)

Aucune.
