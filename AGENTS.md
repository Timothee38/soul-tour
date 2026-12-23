# AGENTS.md — Règles de développement IA (Soul Tour)

Ce fichier définit les règles obligatoires pour tout agent IA (Antigravity, CLI, etc.) intervenant sur **Soul Tour**. En cas de conflit entre une intuition de l'agent et ce document ou `CONTEXTE.md`, ce document prévaut — sauf instruction explicite contraire de l'utilisateur dans le prompt courant.

## 1. Priorité des sources & Ponytail
1. **Prompt utilisateur courant** (corrections, overrides immédiats).
2. **Instructions / handoffs Ponytail** : Toujours vérifier et appliquer les directives, décisions, contraintes ou résumés fournis via **Ponytail** (contexte de session, notes de reprise, changements de cap). Ne jamais ignorer silencieusement une contrainte Ponytail ; si elle contredit `CONTEXTE.md`, signaler l'écart brièvement et proposer la mise à jour de `CONTEXTE.md`.
3. **`CONTEXTE.md`** (état du MVP, architecture, décisions verrouillées).
4. **`README.md`** & fichiers dans `data/` (`worlds.json`, `weapons.json`, `upgrades.json`).

## 2. Périmètre MVP (anti-overengineering)
* Rester strictement sur le **MVP V1** : Antichambre de la Mort (`HUB`), carte du monde pixel art (`WORLD_MAP` avec **Lyon** actif), boucle `RUN` (`ZQSD`, *Faux Spectrale*, vagues, âmes XP, **prompt à 3 cartes cliquables** + `1/2/3`, boss de fin de niveau, cadavre récupérable avec mini-vague).
* **Ne pas implémenter** le multijoueur réseau complet ni les 20 villes en V1 ; préparer uniquement les interfaces/structures minimales (`src/soul_tour/net/protocol.py` et schémas JSON extensibles).
* Éviter les abstractions prématurées, frameworks lourds ou refontes hors tâche.

## 3. Architecture & invariants techniques
* **Séparation stricte `sim/` vs `render/`** : `src/soul_tour/sim/` ne doit **jamais** importer `pygame` / `pygame-ce` ni dépendre d'une fenêtre graphique, afin de rester testable en *headless* (`pytest`).
* **Timestep fixe** : Toute physique, spawn, cooldown, IA et collision tourne sur un pas fixe clampé dans `sim/`.
* **Data-driven** : Les stats d'armes, cartes d'upgrade et niveaux vivent dans `data/*.json`, pas en dur dans le rendu.
* **Performance** : Privilégier la grille spatiale / structures compactes pour les collisions et éviter les allocations massives par tick.
* **Sauvegarde locale** : Respecter `save_state.py` (lanterne, cadavres par niveau, déblocages) sans casser la rétrocompatibilité des clés existantes.

## 4. Workflow propre par tâche
* **Petits lots ciblés** : 1 feature, 1 module ou 1 fix à la fois. Éviter de réécrire 15 fichiers en boucle.
* **Avant d'éditer** : Lire les fichiers concernés et vérifier l'impact sur les tests *headless*.
* **Après édition** :
  * Exécuter `pytest` (et lancer une vérif de démarrage de `soul_tour.main` si pertinent).
  * Résumer : fichiers modifiés, comportement vérifié, hypothèses/limites, dettes éventuelles.
  * Si une décision d'architecture ou de scope change, mettre à jour `CONTEXTE.md` (et signaler ce qu'il faut refléter dans Ponytail).

## 5. Licence & propriété intellectuelle
* Respecter la double licence décrite dans `README.md` :
  * Code (`src/`, `tests/`) : **PolyForm Noncommercial 1.0.0**.
  * Assets, lore, dialogues, données narratives (`assets/`, `data/`, nom *Soul Tour*) : **Tous droits réservés**.
* Ne pas copier de sprites, musiques ou textes propriétaires sous licence incompatible dans le repo.

## 6. Ce qu'un agent ne doit PAS faire
* Inventer des dépendances externes non demandées dans `pyproject.toml`.
* Casser `test_sim_headless.py` ou `test_leveling.py` sans justification explicite.
* Modifier le lore/twist ou supprimer le prompt à 3 cartes / le *corpserun* sans validation de l'utilisateur.
* Prétendre que des tests ou commandes ont été exécutés s'ils ne l'ont pas été.
