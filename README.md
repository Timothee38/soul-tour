# Soul Tour

**Soul Tour** est un *Bullet Heaven* / *Survivors-like* 2D en *high-res dark-fantasy pixel art*, jouable en solo ou en **coop LAN (1 à 4 joueurs)** directement depuis le navigateur. Vous incarnez un **Passeur d'âmes** envoyé par La Mort pour récolter des âmes dans **20 grandes villes** réparties en **4 actes** — jusqu'à la confrontation finale dans **L'Ossuaire des Miroirs**.

> Note : Ce jeu a été en partie vibe-codé avec Antigravity pour expérimenter les workflows IA modernes.

## Fonctionnalités actuelles

* **3 classes jouables** : **Archer** (`soul_bow`), **Cogneur** (`spectral_scythe`), **Mage** (`ofuda`) — chacune avec ses stats et son arsenal exclusif (12 armes au total).
* **Campagne de 20 villes (4 actes) + Boss final caché** :
  * **Acte 1** : Lyon, New York, Londres, Venise, Barcelone
  * **Acte 2** : Tokyo, Séoul, Bali (Ubud), Bangkok, Varanasi
  * **Acte 3** : Mexico, Rio de Janeiro, Cusco, Le Caire, Marrakech
  * **Acte 4** : Le Cap, Sydney, Moscou, Athènes, Istanbul
  * **Acte 5 (secret)** : **L'Ossuaire des Miroirs** (boss en **3 phases / 3 barres de vie**, dialogues inter-phases et cinématique de mort épique)
* **Progression persistante & durée configurable** : âmes de la Lanterne, déblocage séquentiel des villes, **sceaux passifs cumulables** d'une ville à l'autre, longueur de campagne réglable (5 à 20 villes), bouton de reset en 2 étapes, *corpserun* (récupération de 1–2 objets sur son ancienne dépouille).
* **Cinématiques narratives** : dialogues style *Pokémon / Animal Crossing* (intro interactive avec choix, doutes à 1/3 et 2/3, révélation, confrontation, transitions de phases du boss final, épilogue au Paradis).
* **21 arènes custom** : fonds 4:3 et **91 obstacles** classés par acte et par ville avec hitboxes recalées automatiquement sur les pixels opaques PNG (`asset_bounds.py`).
* **Coop LAN 1–4 joueurs** : serveur Python autoritaire (`aiohttp` HTTP + WebSocket), XP partagée sans pause (dock de 3 cartes individuel en bas), réapparition automatique après 15 s.
* **Effets & Polish** : cinématique de mort de boss (zoom, *screen shake*, rayons lumineux, flash blanc-or, particules ascendantes), dash (`Espace`), zoom molette (`WORLD_MAP` et `RUN`).

## Stack Technique

* **Python 3.11+** + **`aiohttp`** (serveur HTTP & WebSocket autoritaire LAN)
* **Client Web HTML5 Canvas** natif en modules ES (`devicePixelRatio` HD/4K, zéro build JS)
* **Données *data-driven*** en JSON (`data/`, un fichier par ville dans `data/worlds/`)
* **Tests *headless*** (`pytest`, zéro dépendance `pygame`/`aiohttp` dans `sim/` et `net/`)

## Installation & Lancement

```powershell
git clone <url-du-repo>
cd soul-tour
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"

# Lancement standard (ouvre http://localhost:8000 et affiche l'URL LAN)
.venv\Scripts\python.exe -m soul_tour.main

# Mode dev (débloque les boutons [DEV] Tout débloquer et Mode Dieu)
.venv\Scripts\python.exe -m soul_tour.main --dev

# Vérification rapide / tests headless
.venv\Scripts\pytest.exe -v
.venv\Scripts\python.exe -m soul_tour.main --smoke-test
```

## Contrôles

* **Déplacement** : `Z` `Q` `S` `D` (ou flèches directionnelles, remappable dans Paramètres)
* **Visée** : Souris
* **Dash (invulnérable)** : `Espace`
* **Choix de carte** : Clic ou touches `1`, `2`, `3`
* **Zoom** : Molette (sur la carte du monde et en run)
* **Audio / Plein écran** : `M` / `F11`
* **Pause / Hitboxes debug** : `Échap` / `H`

## Arborescence

```text
soul-tour/
├── README.md
├── LICENSE
├── pyproject.toml
├── data/
│   ├── worlds.json              # Manifeste (hub, world_defaults, liste world_files)
│   ├── worlds/<world_id>.json   # 1 fichier par ville (21 fichiers faciles à éditer)
│   ├── classes.json             # 3 classes jouables
│   ├── weapons.json             # 12 armes / sorts
│   ├── upgrades.json            # Sceaux passifs cumulables
│   └── story.json               # Dialogues et scènes narratives
├── assets/                      # Voir assets/README.md pour la liste complète
│   ├── audio/
│   │   ├── music/               # 9/22 pistes présentes (13 villes restantes)
│   │   └── sfx/                 # Effets sonores à ajouter
│   ├── backgrounds/
│   │   ├── arenas/              # 21 fonds d'arènes (<world_id>_arena.png)
│   │   └── ui/                  # hub_bg, world_map_bg, story_*.png
│   ├── icons/
│   │   ├── weapons/             # 12 icônes d'armes
│   │   └── seals/               # 6 icônes de sceaux
│   ├── obstacles/
│   │   ├── shared/              # Obstacles partagés (palm_tree, street_lamp, tree…)
│   │   ├── act1..act4/<city>/   # Obstacles propres à chaque ville
│   │   ├── ossuary/             # mirror_pillar
│   │   └── extra/               # Réserves non placées
│   ├── spells/                  # 12 sprites de sorts / projectiles
│   ├── sprites/
│   │   ├── bosses/              # death + 21 boss + phases 2 & 3 Ossuaire
│   │   ├── enemies/             # 5 ennemis communs / élites
│   │   ├── players/             # archer, brawler, mage
│   │   └── props/               # chest, corpse, soul
│   └── frames/                  # Cadres ornementaux optionnels
├── src/soul_tour/
│   ├── main.py                  # Point d'entrée CLI & lancement serveur
│   ├── server.py                # Serveur aiohttp + manifeste d'assets récursif
│   ├── net/protocol.py          # Schéma réseau
│   ├── render/asset_bounds.py   # Scan alpha récursif des hitboxes PNG
│   ├── sim/                     # Simulation headless (aucun import pygame/aiohttp)
│   │   ├── __init__.py          # Chargeurs JSON (hydratation data/worlds/*.json)
│   │   ├── models.py            # Dataclasses, états, configs mondes/classes
│   │   ├── geometry.py          # Collisions, alpha-bounds, steering d'évitement
│   │   ├── boss_ai.py           # Patterns boss, zones télégraphiées, IA ennemis
│   │   ├── world_sim.py         # Boucle de simulation à pas fixe
│   │   ├── combat.py            # Armes, projectiles, arcs, grille spatiale
│   │   ├── leveling.py          # Tirage des 3 cartes & recalcul de stats
│   │   ├── layouts.py           # Générateur d'obstacles pour layouts procéduraux
│   │   └── save_state.py        # Sauvegarde locale & progression campagne
│   └── web/                     # Client HTML5 Canvas modulaire (modules ES)
│       ├── index.html & style.css
│       ├── app.js               # État, WebSocket, inputs, DOM & boucle RAF
│       ├── assets.js            # Chargeur PNG résolu via asset_manifest
│       ├── audio.js             # Musiques MP3, SFX et blips de dialogue
│       ├── transitions.js       # Transitions fade / iris / map_zoom
│       ├── story_ui.js          # Contrôleur de dialogues et FX narratifs
│       ├── render_menus.js      # Rendu Hub et Carte du monde
│       ├── render_run.js        # Rendu Arène, entités et cinématiques boss
│       └── render_hud.js        # HUD en jeu
└── tests/
    ├── test_leveling.py
    └── test_sim_headless.py
```

## Ce qu'il reste à faire

Les **visuels (21 arènes, 91 obstacles, boss, classes, armes, sceaux, sorts)** sont globalement terminés. Le chantier principal restant est l'**audio** :

1. **Musiques manquantes (`assets/audio/music/`, 13/22 restantes)** :
   - **Acte 2** : `bali_ubud.mp3`, `bangkok.mp3`, `varanasi.mp3`
   - **Acte 3** : `mexico_city.mp3`, `rio.mp3`, `cusco.mp3`, `cairo.mp3`, `marrakech.mp3`
   - **Acte 4** : `cape_town.mp3`, `sydney.mp3`, `moscow.mp3`, `athens.mp3`, `istanbul.mp3`
2. **Effets sonores (`assets/audio/sfx/`)** :
   - Dossier actuellement vide (le jeu utilise des bips synthétiques Web Audio en secours).
   - Sons à ajouter : `scythe`, `bow`, `projectile`, `hit`, `soul`, `dash`, `player_hurt`, `level_up`, `card_select`, `boss_spawn`, `boss_death`, `corpse_recover`, `chest_heal`, `chest_ambush`, `victory`, `defeat`.
3. **Finitions visuelles optionnelles** :
   - Fonds de cinématiques supplémentaires (`story_sanctuary.png`, `story_doubt.png`, `story_suspicion.png`, `story_revelation.png`, `story_confrontation.png`).
   - Cadres ornementaux style LoL (`assets/frames/hud_frame.png`, `arena_border.png`).
   - Optimisation / redimensionnement des PNG nouvellement ajoutés (> 5 Mo) pour limiter l'usage mémoire navigateur.

## Licence

* **Code source (`src/`, `tests/`)** : sous licence [PolyForm Noncommercial License 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0/) — consultation, fork, modification et *self-hosting* gratuits à des fins non commerciales.
* **Assets, narration & identité (`assets/`, `data/`, nom *Soul Tour*, lore, dialogues)** : **Tous droits réservés (All Rights Reserved)**.
