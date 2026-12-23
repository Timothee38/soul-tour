# ADR-005 — Boucle de gameplay, visée souris, difficulté et persistance

* **Statut** : Accepté
* **Date** : 2026-12-23

## Contexte
Les retours de playtest ont affiné le feeling de jeu souhaité par rapport au brief initial (remplacement du tir auto uniquement par une visée à la souris, arme de départ à distance, boss lié à la progression plutôt qu'au temps, et réglages accessibles).

## Décision
1. **Arme de départ : *Arc Spectral* (`soul_bow`)** : tire des flèches rapides en éventail vers le curseur (Niv. 1 → 5). La *Faux Spectrale* (`spectral_scythe`) reste disponible dans le pool de cartes à débloquer.
2. **Visée à la souris** : `InputState` porte `aim_x` / `aim_y` (coordonnées monde). La faux, l'arc, les *Ofuda* (avec guidage limité à un cône frontal de 52°), les *Chaînes d'Exorcisme* et le *Canon de Châtier* visent la direction du curseur, accompagnée d'un réticule discret.
3. **Progression & 3 cartes** : pause simulation sur `LEVEL_UP`, tirage pondéré de 3 cartes distinctes cliquables ou via `1`/`2`/`3` (compatible AZERTY via scancodes).
4. **Boss par niveau selon la difficulté** (remplace le timer fixe de 2m30 / 2m) :
   * **Facile (`easy`)** : `×0.75` PV/dégâts, `×0.90` vitesse, vagues `×1.15` intervalle, **Boss Niv. 10**.
   * **Normal (`medium`, défaut)** : `×1.0` partout, **Boss Niv. 20**.
   * **Difficile (`hard`)** : `×1.35` PV/dégâts, `×1.12` vitesse, vagues `×0.85` intervalle, **Boss Niv. 30**.
   * Courbe XP adoucie : `20 + 14*(n-1) + (n-1)²`.
5. ***Corpserun* immédiat** : à la mort, la position et 1–2 armes/upgrades sont sauvegardées par niveau. Au contact de la dépouille lors d'une run suivante, les objets sont rendus immédiatement et une mini-vague d'embuscade apparaît autour du joueur.
6. **Sauvegarde locale rétrocompatible** (`save_state.py`) : écriture atomique JSON dans `save_state.json` contenant `lantern_souls`, `unlocked_worlds`, `completed_worlds`, `corpses`, stats globales et `settings` (`UserSettings` : volumes musique/effets, difficulté, remapping des touches avec secours flèches directionnelles).

## Conséquences
* **+** Gameplay plus actif et expressif (visée souris + arc de départ + obstacles bloquant les tirs).
* **+** Rythme de fin de niveau directement corrélé au build et à la difficulté choisie.
* **−** Écart assumé par rapport au brief initial (chronomètre boss et Faux au départ) reflété dans `CONTEXTE.md`.
