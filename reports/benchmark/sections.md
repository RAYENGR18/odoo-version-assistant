# Expérience : regroupement des résultats par section

Date : 2026-12-23. 50 questions, requête anglaise (`query_en`). Variante « par section » : on demande 40 résultats, on ne garde que le premier morceau de chaque section, puis on coupe au top k. La recherche du projet n'est pas modifiée.

| Mode | Variante | Sections distinctes (top 5) | Recall@1 | Recall@3 | Recall@5 | Recall@10 | MRR |
|---|---|---|---|---|---|---|---|
| bm25 | sans regroupement | 4.709 | 0.500 | 0.820 | 0.900 | 0.940 | 0.653 |
| bm25 | par section | 5.000 | 0.500 | 0.820 | 0.900 | 0.940 | 0.654 |
| dense | sans regroupement | 4.491 | 0.520 | 0.820 | 0.880 | 0.940 | 0.680 |
| dense | par section | 5.000 | 0.520 | 0.840 | 0.880 | 0.940 | 0.689 |
| hybrid | sans regroupement | 4.673 | 0.540 | 0.880 | 0.940 | 1.000 | 0.716 |
| hybrid | par section | 5.000 | 0.540 | 0.900 | 0.940 | 1.000 | 0.718 |

Une bonne réponse étant comptée au niveau de la section, le regroupement ne peut qu'avancer la première bonne section : l'écart mesure la place perdue par les morceaux en double.
