# Soul Tour

**Soul Tour** est un *Bullet Heaven* / *Survivors-like* 2D open-source (source-available) en pixel art développé en Python. Vous incarnez un **Passeur d'âmes** envoyé par son Maître pour récolter des âmes dans une Lanterne à travers les grandes villes du monde — en commençant par **Lyon**.

> Note : Il s'agit d'un jeu que j'aurais en partie vibe-codé à l'aide d'Antigravity pour me faire la main sur les modèles actuels d'IA 

## Concept & Lore (MVP)

* **Le Passeur & la Lanterne** : Vous partez avec une **Faux Spectrale** et devez survivre aux vagues qui montent en intensité jusqu'au **Gardien de Lyon** (boss de fin de niveau).
* **Progression en run** : Les mobs lâchent des âmes (XP). À chaque montée de niveau, la simulation se met en pause et un **prompt à 3 cartes cliquables** (ou raccourcis `1` / `2` / `3`) vous laisse choisir entre améliorer une arme existante, débloquer une nouvelle arme (*Ofuda*, *Chaînes d'Exorcisme*, *Encensoir*, *Canon de Châtier*) ou poser un modificateur.
* **Mort & Cadavre (*Corpserun*)** : Si vous tombez, votre ancien corps reste en balise sur la carte. Revenir le chercher au run suivant déclenche une mini-vague et vous permet de récupérer **1 à 2 armes/upgrades** de la tentative précédente.
* **Architecture prête pour le multi** : La simulation (`sim/`) est découplée du rendu (`render/`) et prépare une base sérialisable (`net/protocol.py`) pour un futur mode multijoueur *self-hosted*.

## Stack Technique

* **Python 3.11+** + **`aiohttp`** (serveur HTTP & WebSocket autoritaire LAN, 1 à 4 joueurs)
* **Client Web HTML5 Canvas** natif (`devicePixelRatio` HD/4K, zéro build JS)
* Données *data-driven* en JSON (`data/`)
* Tests *headless* (`pytest`)

## Lancement & Multijoueur LAN

```powershell
.venv\Scripts\python.exe -m soul_tour.main
```

Le serveur démarre sur `http://localhost:8000` (ouvert automatiquement dans le navigateur) et affiche l'**URL LAN** à partager (ex. `http://192.168.x.x:8000`) pour que jusqu'à **3 amis** rejoignent la partie en local depuis leur navigateur sans rien installer.

## Arborescence

```text
soul-tour/
├── README.md
├── LICENSE
├── pyproject.toml
├── data/
│   ├── worlds.json          # Hub + carte du monde (Lyon actif en V1, autres verrouillés)
│   ├── weapons.json         # Faux spectrale + arsenal déblocable
│   └── upgrades.json        # Pool de cartes d'upgrade
├── src/
│   └── soul_tour/
│       ├── __init__.py
│       ├── main.py          # Boucle principale & transitions d'états (HUB, WORLD_MAP, RUN)
│       ├── sim/
│       │   ├── world_sim.py     # Tick fixe, vagues, âmes, boss, corpserun
│       │   ├── combat.py        # Projectiles, arcs de faux, collisions, grille spatiale
│       │   ├── leveling.py      # Tirage de 3 cartes & application
│       │   └── save_state.py    # Sauvegarde locale (lanterne, cadavres, déblocages)
│       ├── render/
│       │   ├── sprites.py       # Génération pixel-art placeholder + chargeur PNG
│       │   ├── hud.py           # HUD, barres, overlay 3 cartes cliquables
│       │   └── world_map.py     # Antichambre de la Mort & carte du monde pixel art
│       └── net/
│           └── protocol.py      # Squelette pour futur multijoueur self-hosted
└── tests/
    ├── test_leveling.py
    └── test_sim_headless.py

```

## Installation & Lancement

```bash
git clone <url-du-repo>
cd soul-tour
python -m venv .venv
source .venv/bin/activate  # Windows : .venv\Scripts\activate
pip install -e ".[dev]"

```

Lancer le jeu :

```bash
python -m soul_tour.main

```

Lancer les tests *headless* :

```bash
pytest

```

## Contrôles (V1)

* **Déplacement** : `Z` `Q` `S` `D` (ou flèches directionnelles)
* **Choix d'upgrade** : Clic sur l'une des 3 cartes ou touches `1`, `2`, `3`
* **Carte / Menus** : Souris ou `Entrée` / `Échap`

## Roadmap Courte

1. **V1 (MVP)** : Antichambre de la Mort, carte pixel art, niveau Lyon, Faux Spectrale, prompt 3 cartes, boss, cadavre récupérable, sprites placeholder + chargeur PNG.
2. **V2** : Nouvelles villes/biomes (Tokyo, NYC, Indonésie, Mexique…), variations visuelles de la Lanterne, SFX/musique.
3. **V3** : Serveur multijoueur *self-hosted* basé sur `net/protocol.py` et arc final contre le Maître.

## Licence

* **Code source (`src/`, `tests/`)** : sous licence [PolyForm Noncommercial License 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0/) — consultation, fork, modification et *self-hosting* gratuits autorisés à des fins non commerciales. Toute exploitation commerciale (notamment la vente de builds sur Steam ou d'autres boutiques) est interdite.
* **Assets, narration & identité (`assets/`, `data/`, nom *Soul Tour*, lore, dialogues)** : **Tous droits réservés (All Rights Reserved)**.
