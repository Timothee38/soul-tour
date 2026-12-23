# CONTEXTE.md — État & Décisions de Soul Tour

> Dernière mise à jour : 2026-12-23 (initialisation repo vierge)

## 1. Résumé du projet
* **Nom** : Soul Tour
* **Type** : *Bullet Heaven* / *Survivors-like* 2D pixel art en Python 3.11+ (`pygame-ce` / `pygame`), open-source *source-available*.
* **Boucle cœur** : Déplacement `ZQSD` (flèches en secours), arme de départ **Faux Spectrale**, vagues progressives, collecte d'âmes (XP), pause + **prompt à 3 cartes cliquables** (`1`/`2`/`3`), boss de fin de niveau, mort avec **cadavre récupérable** (déclenche une mini-vague, rend 1–2 armes/upgrades de la run précédente).

## 2. Lore & direction (résumé opérationnel)
* Joueur : Passeur d'âmes envoyant des âmes dans la Lanterne de son Maître (twist long terme : le Maître / fausse Mort est le Diable ; les villes traversées révèlent l'ambiguïté de la récolte).
* Style : Pixel art coloré, inspiration manga/japonisante + clins d'œil culturels (dont **Lyon** en premier niveau jouable).

## 3. Décisions verrouillées
* **MVP V1** : 1 hub (`HUB` — Antichambre de la Mort), 1 carte du monde pixel art (`WORLD_MAP`) avec **Lyon** débloqué et futures villes (Tokyo, NYC, Indonésie, Mexique…) en placeholders/verrouillées.
* **Séparation code** : `sim/` headless testable, `render/` isolé, `net/protocol.py` préparé pour un futur multijoueur *self-hosted* (non implémenté en V1).
* **Licence** : Code en **PolyForm Noncommercial 1.0.0** ; assets, lore et identité *Soul Tour* en **All Rights Reserved**.

## 4. État actuel du dépôt
* [ ] Repo initialisé (`pyproject.toml`, `LICENSE`, `README.md`, `AGENTS.md`, `CONTEXTE.md`)
* [ ] Données `data/worlds.json`, `data/weapons.json`, `data/upgrades.json`
* [ ] `src/soul_tour/sim/` (`world_sim.py`, `combat.py`, `leveling.py`, `save_state.py`)
* [ ] `src/soul_tour/render/` (`sprites.py`, `hud.py`, `world_map.py`)
* [ ] `src/soul_tour/net/protocol.py`
* [ ] `tests/test_leveling.py`, `tests/test_sim_headless.py`

## 5. Synchronisation Ponytail & Handoffs
* Utiliser ce bloc pour noter les points clés à garder alignés avec **Ponytail** entre sessions :
  * **Décision active** : Garder la V1 centrée sur Lyon + 3 cartes + corpserun.
  * **Risque surveillé** : Performance des collisions/entités en Python pur (prévoir grille spatiale dès l'étape combat).
  * **Prochaine étape** : Étape 1 de la spec (squelette repo + `data/*.json` + tests headless).

## 6. Questions ouvertes / dettes connues
* Format exact des spritesheets PNG définitifs (vs générateur placeholder V1).
* Choix final du transport réseau pour la V3 *self-hosted* (WebSockets vs UDP).
