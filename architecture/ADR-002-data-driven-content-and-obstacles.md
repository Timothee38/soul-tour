# ADR-002 — Contenu data-driven JSON, obstacles génériques et coffres

* **Statut** : Accepté
* **Date** : 2026-12-23

## Contexte
Le jeu doit démarrer avec **Lyon** en V1 tout en facilitant l'ajout de 20+ villes futures (Tokyo, NYC, Indonésie, Mexique…) ainsi que la personnalisation des décors, armes, améliorations et coffres sans réécrire la logique moteur.

## Décision
1. **Données dans `data/*.json`** :
   * `data/worlds.json` : `HUB`, villes de la `WORLD_MAP`, paliers de vagues, ennemis, boss, `boss_levels`, `ambush_wave`, `chests`, `lake` et `obstacles`.
   * `data/weapons.json` : stats par niveau (1–5) pour chaque arme (`soul_bow`, `spectral_scythe`, `ofuda`, `exorcism_chains`, `censer`, `chastise_cannon`).
   * `data/upgrades.json` : pondérations des catégories (`weapon_upgrade`, `new_weapon`, `passive`) et sceaux passifs.
2. **Obstacles génériques** : chaque monde peut déclarer une liste `"obstacles"` supportant les formes `"rect"` (barre d'immeuble, rivière), `"circle"` (arbre, pilier) et `"ellipse"` (lac/bassin), un nom de `"sprite"` libre (`assets/obstacles/<sprite>.png`), et `"blocks_projectiles"` (`true`/`false`).
   * Les entités glissent autour de tous les obstacles (`_resolve_obstacles`, 2 passes).
   * Les projectiles ne sont stoppés que si `blocks_projectiles: true` (les orbes explosifs explosent alors à l'impact).
3. **Coffres dynamiques** : chaque carte peut configurer `"chests"` (nombre initial, max actif, intervalle de spawn, chance de soin, montant de PV, embuscade de 3 à 4 ennemis).

## Conséquences
* **+** Équilibrage et level design rapides sans toucher au code Python.
* **+** Ajout immédiat de nouveaux types d'obstacles dès qu'un sprite PNG est déposé dans `assets/obstacles/`.
* **−** Une validation de schéma JSON plus stricte sera utile lorsque le nombre de villes augmentera.
