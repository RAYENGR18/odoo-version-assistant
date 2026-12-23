# Évaluation des réponses de l'agent

Date : 2026-12-23. Modèle qui répond : `groq:qwen/qwen3.8-27b`. Juge : `groq:openai/gpt-oss-20b`. 50 questions évaluées.

Le juge est un modèle différent de celui qui répond.

## Résultats

| Groupe | n | Sans réponse | 1er outil correct | Outil attendu appelé | Appels ratés | Citations valides | Cite une référence | Fidélité /5 | Justesse /5 | Temps médian (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| Total | 50 | 0.000 | 0.900 | 0.920 | 0.160 | 1.000 | 0.960 | 4.520 | 4.780 | 4.585 |
| comparaison | 10 | 0.000 | 0.500 | 0.600 | 0.300 | 1.000 | 0.800 | 4.500 | 4.300 | 3.595 |
| depannage | 10 | 0.000 | 1.000 | 1.000 | 0.200 | 1.000 | 1.000 | 4.600 | 4.900 | 4.385 |
| recherche | 30 | 0.000 | 1.000 | 1.000 | 0.100 | 1.000 | 1.000 | 4.500 | 4.900 | 6.185 |

Les proportions vont de 0 à 1. « Sans réponse » : part des questions restées sans réponse après les nouveaux essais ; elles comptent comme ratées dans les autres colonnes, sauf les notes du juge, calculées sur les réponses obtenues. « Appels ratés » : part des questions avec au moins un appel d'outil mal formé, refusé par l'outil ou rejeté par le fournisseur.

## Détail par question

| Question | Outils appelés | Essais rejetés | 1er outil correct | Citations valides | Cite une référence | Fidélité | Justesse | Temps (s) |
|---|---|---|---|---|---|---|---|---|
| R18-01 | search_docs, search_docs | 0 | oui | oui | oui | 4 | 5 | 4.450 |
| R18-02 | search_docs, search_docs | 0 | oui | oui | oui | 5 | 5 | 4.160 |
| R18-03 | search_docs, search_docs | 0 | oui | oui | oui | 5 | 5 | 21.760 |
| R18-04 | search_docs | 0 | oui | oui | oui | 4 | 5 | 3.850 |
| R18-05 | search_docs | 0 | oui | oui | oui | 4 | 5 | 6.160 |
| R18-06 | search_docs, search_docs | 0 | oui | oui | oui | 4 | 5 | 42.760 |
| R18-07 | search_docs, search_docs | 1 | oui | oui | oui | 4 | 5 | 39.360 |
| R18-08 | search_docs, search_docs | 0 | oui | oui | oui | 5 | 5 | 37.250 |
| R18-09 | search_docs | 0 | oui | oui | oui | 5 | 5 | 39.070 |
| R18-10 | search_docs, search_docs | 0 | oui | oui | oui | 5 | 5 | 53.560 |
| R18-11 | search_docs, search_docs | 0 | oui | oui | oui | 5 | 5 | 39.020 |
| R18-12 | search_docs, search_docs | 0 | oui | oui | oui | 4 | 5 | 30.900 |
| R18-13 | search_docs, search_docs | 0 | oui | oui | oui | 5 | 5 | 36.730 |
| R18-14 | search_docs, search_docs | 0 | oui | oui | oui | 5 | 5 | 42.210 |
| R18-15 | search_docs, search_docs | 0 | oui | oui | oui | 4 | 5 | 37.590 |
| R19-01 | search_docs, search_docs | 2 | oui | oui | oui | 5 | 5 | 42.770 |
| R19-02 | search_docs, search_docs | 0 | oui | oui | oui | 5 | 5 | 56.620 |
| R19-03 | search_docs, search_docs | 0 | oui | oui | oui | 3 | 3 | 4.400 |
| R19-04 | search_docs, search_docs | 0 | oui | oui | oui | 5 | 5 | 3.000 |
| R19-05 | search_docs, search_docs | 0 | oui | oui | oui | 5 | 5 | 4.170 |
| R19-06 | search_docs | 0 | oui | oui | oui | 3 | 5 | 7.430 |
| R19-07 | search_docs, search_docs | 0 | oui | oui | oui | 4 | 5 | 4.550 |
| R19-08 | search_docs, search_docs | 0 | oui | oui | oui | 4 | 5 | 6.210 |
| R19-09 | search_docs, search_docs | 0 | oui | oui | oui | 4 | 5 | 5.630 |
| R19-10 | search_docs, search_docs | 0 | oui | oui | oui | 5 | 5 | 4.510 |
| R19-11 | search_docs, search_docs | 0 | oui | oui | oui | 5 | 5 | 3.490 |
| R19-12 | search_docs | 1 | oui | oui | oui | 5 | 5 | 2.800 |
| R19-13 | search_docs, search_docs | 0 | oui | oui | oui | 5 | 5 | 3.500 |
| R19-14 | search_docs, search_docs | 0 | oui | oui | oui | 5 | 4 | 3.870 |
| R19-15 | search_docs, search_docs | 0 | oui | oui | oui | 4 | 5 | 4.770 |
| C-01 | compare_versions, compare_versions | 0 | oui | oui | oui | 5 | 5 | 3.510 |
| C-02 | compare_versions, compare_versions | 0 | oui | oui | oui | 4 | 5 | 3.840 |
| C-03 | compare_versions, compare_versions | 0 | oui | oui | oui | 5 | 5 | 3.420 |
| C-04 | search_docs, search_docs | 0 | non | oui | non | 5 | 4 | 3.080 |
| C-05 | compare_versions, search_docs, search_docs | 0 | oui | oui | oui | 5 | 3 | 4.620 |
| C-06 | compare_versions, compare_versions | 0 | oui | oui | non | 1 | 1 | 2.250 |
| C-07 | search_docs | 1 | non | oui | oui | 5 | 5 | 4.620 |
| C-08 | find_troubleshooting, search_docs | 0 | non | oui | oui | 5 | 5 | 3.560 |
| C-09 | search_docs, search_docs | 1 | non | oui | oui | 5 | 5 | 3.630 |
| C-10 | search_docs, search_docs, compare_versions | 1 | non | oui | oui | 5 | 5 | 5.750 |
| D-01 | find_troubleshooting, search_docs | 1 | oui | oui | oui | 5 | 5 | 3.980 |
| D-02 | find_troubleshooting, search_docs | 0 | oui | oui | oui | 5 | 5 | 4.230 |
| D-03 | find_troubleshooting, search_docs | 0 | oui | oui | oui | 5 | 5 | 4.380 |
| D-04 | find_troubleshooting, search_docs | 1 | oui | oui | oui | 5 | 5 | 4.140 |
| D-05 | find_troubleshooting, search_docs | 0 | oui | oui | oui | 4 | 5 | 6.710 |
| D-06 | find_troubleshooting, search_docs | 0 | oui | oui | oui | 5 | 5 | 4.980 |
| D-07 | find_troubleshooting, search_docs | 0 | oui | oui | oui | 2 | 5 | 4.390 |
| D-08 | find_troubleshooting, search_docs | 0 | oui | oui | oui | 5 | 5 | 3.190 |
| D-09 | find_troubleshooting, search_docs | 0 | oui | oui | oui | 5 | 5 | 5.280 |
| D-10 | find_troubleshooting, search_docs | 0 | oui | oui | oui | 5 | 4 | 5.250 |
