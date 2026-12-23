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
* [x] Repo initialisé (`pyproject.toml`, `LICENSE`, `README.md`, `AGENTS.md`, `CONTEXTE.md`, `architecture/`)
* [x] Données `data/worlds.json`, `data/weapons.json`, `data/upgrades.json`
* [x] `src/soul_tour/sim/` (`world_sim.py`, `combat.py`, `leveling.py`, `save_state.py`) — compatible 1–4 joueurs
* [x] `src/soul_tour/server.py` (`aiohttp` HTTP + WebSocket autoritaire LAN)
* [x] `src/soul_tour/web/` (client HTML5 Canvas HD `devicePixelRatio`, audio fade, transitions, placeholders PNG)
* [x] `src/soul_tour/net/protocol.py`
* [x] `tests/test_leveling.py`, `tests/test_sim_headless.py`

## 5. Synchronisation Ponytail & Handoffs
* Utiliser ce bloc pour noter les points clés à garder alignés avec **Ponytail** entre sessions :
  * **Décision active** : Client Web HTML5 Canvas unique + serveur Python autoritaire LAN (`aiohttp`, 1–4 joueurs, voir [ADR-007](architecture/ADR-007-web-client-and-lan-multiplayer.md)). `data/worlds.json` (schema v2) référence désormais **20 villes en 4 actes** (seul **France — Lyon** `unlocked: true` en V1) + le **21ᵉ niveau caché/hors-carte** (*Le Sanctuaire / Les Enfers*, `lantern_distortion` de `0.0` à `1.0`). En coop : XP partagée **sans pause** (bandeau 3 cartes par joueur), réapparition automatique **15 s** près d'un allié, Game Over seulement si toute l'équipe tombe. Arme de départ **Arc Spectral**, obstacles data-driven, cadres style LoL, boss **Niv. 10 / 20 / 30**, musique `hub` partagée.
  * **Risque surveillé** : Bande passante snapshots JSON à 30 Hz si les vagues grossissent beaucoup (envisager deltas/compression si besoin).
  * **Prochaine étape** : Remplir progressivement `assets/` (PNG et SFX/musiques, voir `assets/README.md`), playtest LAN à 2–4 joueurs, puis V2 (Tokyo, NYC, Indonésie, Mexique).

## 6. Questions ouvertes / dettes connues
* Format exact des spritesheets PNG définitifs (vs générateur placeholder V1).
* Choix final du transport réseau pour la V3 *self-hosted* (WebSockets vs UDP).
