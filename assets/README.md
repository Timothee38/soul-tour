# Bibliothèque d'assets — Soul Tour

Tous les fichiers de ce dossier sont **optionnels** : tant qu'un fichier n'est pas présent, le jeu reste jouable et affiche un **placeholder minimaliste** (damier magenta/gris + bordure + nom du fichier manquant) pour repérer immédiatement ce qu'il reste à créer.

> Licence : tout le contenu placé dans `assets/` est **Tous droits réservés (All Rights Reserved)** conformément à `LICENSE` et `README.md`.

---

## 1. Sprites (`assets/sprites/`)

Format recommandé : **PNG avec fond transparent (RGBA)**.
Pour chaque entité animable, le jeu cherche d'abord une paire d'animation (`<nom>_0.png` et `<nom>_1.png`), puis un fichier unique (`<nom>.png`).

| Fichier | Description | Taille conseillée |
| :--- | :--- | :--- |
| `player.png` *(ou `player_0.png` / `player_1.png`)* | Le Passeur d'âmes (tourné vers la droite ; retourné auto à gauche) | `128×128` ou `192×224` |
| `wisp.png` *(ou `_0` / `_1`)* | Feu-follet du Rhône | `96×96` |
| `shade_runner.png` *(ou `_0` / `_1`)* | Ombre de l'Allée | `96×96` |
| `bell_stalker.png` *(ou `_0` / `_1`)* | Sonneur Brumeux | `128×128` |
| `lantern_brute.png` *(ou `_0` / `_1`)* | Colosse de Fonte | `160×160` |
| `boss_lyon.png` *(ou `_0` / `_1`)* | **Gardien de Lyon** (boss) | `256×256` |
| `corpse.png` | Dépouille / balise du joueur (*Corpserun*) | `128×128` |
| `soul.png` | Orbe d'âme (XP) | `64×64` |
| `chest.png` | Coffre de la carte (soin ou embuscade 3–4 mobs) | `96×96` |

---

## 2. Icônes (`assets/icons/`)

Format recommandé : **PNG transparent RGBA**, carré (`128×128` ou `256×256`).
Utilisées dans le HUD (armes équipées) et dans le prompt à 3 cartes.

| Fichier | Rôle |
| :--- | :--- |
| `soul_bow.png` | Arc Spectral (arme de départ) |
| `spectral_scythe.png` | Faux Spectrale |
| `ofuda.png` | Ofuda |
| `exorcism_chains.png` | Chaînes d'Exorcisme |
| `censer.png` | Encensoir |
| `chastise_cannon.png` | Canon de Châtier |
| `seal.png` | Icône générique de sceau passif *(ou `seal_haste.png`, `seal_reach.png`, `seal_magnet.png`, `seal_vitality.png`, `seal_swiftness.png`, `seal_might.png`)* |

*(Note : le chargeur accepte aussi `assets/sprites/icon_<id>.png` en secours.)*

---

## 3. Obstacles (`assets/obstacles/`)

Chaque entrée dans `"obstacles"` de `data/worlds.json` indique un nom de `"sprite"` libre (ex. `building`, `tree`, `river`, `wall`, `fountain`…). Format recommandé : **PNG transparent RGBA**.

| Fichier (exemples Lyon) | Forme dans `worlds.json` | Bloque les projectiles ? |
| :--- | :--- | :--- |
| `building.png` | `rect` (barre d'immeuble) | Oui (`blocks_projectiles: true`) |
| `tree.png` | `circle` (arbre) | Oui (`blocks_projectiles: true`) |
| `river.png` | `rect` (bras de rivière) | Non (`blocks_projectiles: false`) |

---

## 4. Contours / Cadres style LoL (`assets/frames/`)

Optionnels — tant qu'ils sont absents, un cadre ornemental doré/fer forgé minimaliste est affiché par défaut.

| Fichier | Rôle | Taille conseillée |
| :--- | :--- | :--- |
| `lyon_border.png` *(ou générique `arena_border.png`)* | Contour décoratif superposé aux bords de l'arène | `3200×2400` (centre transparent) |
| `hud_frame.png` | Cadre d'écran ornemental affiché par-dessus le jeu pendant `RUN` | `1920×1080` ou `3840×2160` (centre transparent) |

---

## 5. Fonds / Arènes (`assets/backgrounds/`)

Optionnels — si présents, ils remplacent le fond dessiné par défaut.

* **Zone jouable (`playable_area`)** : `1600×1200` monde (`20×15` cases de `80 px`).
* **Bande décorative extérieure (`border_tiles: 3`)** : **3 cases (`240 px`) tout autour**, soit une surface totale visible de **`2080×1680`** monde. La caméra déborde sur cette bande quand le joueur approche des bords, mais il reste bloqué dans `playable_area`.
* Tu peux aussi placer des sprites purement décoratifs (sans collision) dans `"decorations"` de `data/worlds.json` (coordonnées pouvant être négatives, ex. `x: -160, y: -80, w: 80, h: 80, sprite: "tree"`).

| Fichier | Rôle | Taille conseillée |
| :--- | :--- | :--- |
| `lyon_arena.png` *(ou `<world_id>_arena.png`)* | Carte complète incluant les 3 cases décoratives autour (`2080×1680` monde) | `4160×3360` (ou `2080×1680`) |
| `hub_bg.png` | Antichambre de la Mort (`HUB`) | `1920×1080` ou `3840×2160` |
| `world_map_bg.png` | Fond de la Carte du Monde (`WORLD_MAP`) | `1920×1080` ou `3840×2160` |

---

## 6. Audio (`assets/audio/`)

Le jeu est **silencieux sans erreur** si les fichiers sont absents. Touche **`M`** en jeu pour couper/réactiver le son.

### Bruitages — `assets/audio/sfx/` (`.wav` ou `.ogg`)
| Fichier | Déclencheur |
| :--- | :--- |
| `bow.wav` / `.ogg` | Tir de l'Arc Spectral *(retombe sur `projectile` si absent)* |
| `scythe.wav` / `.ogg` | Coup de Faux Spectrale |
| `projectile.wav` / `.ogg` | Tir d'arme à projectile / onde |
| `hit.wav` / `.ogg` | Ennemi touché (anti-spam intégré) |
| `soul.wav` / `.ogg` | Âme collectée (anti-spam intégré) |
| `level_up.wav` / `.ogg` | Montée de niveau |
| `card_select.wav` / `.ogg` | Choix d'une carte d'upgrade |
| `chest_heal.wav` / `.ogg` | Coffre de soin ouvert |
| `chest_ambush.wav` / `.ogg` | Coffre piégé (embuscade) |
| `corpse_recover.wav` / `.ogg` | Dépouille récupérée |
| `boss_spawn.wav` / `.ogg` | Apparition du boss |
| `player_hurt.wav` / `.ogg` | Dégâts subis par le joueur |
| `victory.wav` / `.ogg` | Victoire |
| `defeat.wav` / `.ogg` | Défaite |

### Musiques — `assets/audio/music/` (`.ogg`, `.mp3` ou `.wav`, jouées en boucle)
| Fichier | Écran |
| :--- | :--- |
| `hub.ogg` | Antichambre de la Mort & Carte du Monde |
| `lyon.ogg` | Niveau Lyon |
