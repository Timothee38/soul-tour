# Bibliothèque d'assets — Soul Tour

Tous les fichiers de ce dossier sont **optionnels** : tant qu'un fichier n'est pas présent, le jeu reste jouable et affiche un **placeholder minimaliste** (damier magenta/gris + bordure + nom du fichier manquant) pour repérer immédiatement ce qu'il reste à créer.

> Licence : tout le contenu placé dans `assets/` est **Tous droits réservés (All Rights Reserved)** conformément à `LICENSE` et `README.md`.

---

## 1. Sprites (`assets/sprites/`)

Format recommandé : **PNG avec fond transparent (RGBA)**.
Pour chaque entité animable, le jeu cherche d'abord une paire d'animation (`<nom>_0.png` et `<nom>_1.png`), puis un fichier unique (`<nom>.png`).

### Classes jouables & personnages
| Fichier | Description | Taille conseillée |
| :--- | :--- | :--- |
| `player_archer.png` *(ou `_0` / `_1`)* | **Archer** (*Chasseur d'Âmes*) — tourné vers la droite ; retourné auto à gauche | `128×128` ou `192×224` |
| `player_brawler.png` *(ou `_0` / `_1`)* | **Cogneur** (*Briseur de Lanternes*) | `128×128` ou `192×224` |
| `player_mage.png` *(ou `_0` / `_1`)* | **Mage** (*Tisseur d'Arcanes*) | `128×128` ou `192×224` |
| `death.png` *(ou `death_0.png`)* | **La Mort** (portrait dans les dialogues / cinématiques) | `168×196` ou `256×256` |

### Ennemis, boss & objets
| Fichier | Description | Taille conseillée |
| :--- | :--- | :--- |
| `wisp.png` *(ou `_0` / `_1`)* | Feu-follet | `96×96` |
| `shade_runner.png` *(ou `_0` / `_1`)* | Ombre de l'Allée | `96×96` |
| `bell_stalker.png` *(ou `_0` / `_1`)* | Sonneur Brumeux | `128×128` |
| `lantern_brute.png` *(ou `_0` / `_1`)* | Colosse de Fonte | `160×160` |
| `mirror_elite.png` *(ou `_0` / `_1`)* | **Reflet d'Élite** (invoqué dans *L'Ossuaire des Miroirs*) | `160×160` |
| `boss_<world_id>.png` *(ou `_0` / `_1`)* | Boss de chaque ville (`boss_lyon.png`, `boss_nyc.png`, `boss_tokyo.png`, …) | `256×256` |
| `death.png`, `boss_mirror_ossuary_p2.png`, `boss_mirror_ossuary_p3.png` | **Boss Final (Ossuaire)** — 1 sprite par phase (Phase 1 = `death.png`, Phase 2 = `_p2`, Phase 3 = `_p3`) | `384×512` |
| `corpse.png` | Dépouille / balise du joueur (*Corpserun*) | `128×128` |
| `soul.png` | Orbe d'âme (XP) | `64×64` |
| `chest.png` | Coffre de la carte (soin ou embuscade 3–4 mobs) | `96×96` |

---

## 2. Icônes (`assets/icons/`)

Format recommandé : **PNG transparent RGBA**, carré (`128×128` ou `256×256`).
Utilisées dans le HUD (armes équipées) et dans le prompt à 3 cartes.

### Archer
| Fichier | Rôle |
| :--- | :--- |
| `soul_bow.png` | Arc Spectral *(départ)* |
| `arrow_volley.png` | Pluie de Flèches |
| `exorcism_chains.png` | Chaînes d'Exorcisme |
| `spirit_hawk.png` | Faucon Spectral |

### Cogneur
| Fichier | Rôle |
| :--- | :--- |
| `spectral_scythe.png` | Faux Spectrale *(départ)* |
| `iron_gauntlets.png` | Gantelets de Fer |
| `ground_slam.png` | Onde Sismique |
| `chastise_cannon.png` | Canon de Châtier |

### Mage
| Fichier | Rôle |
| :--- | :--- |
| `ofuda.png` | Ofuda *(départ)* |
| `censer.png` | Encensoir |
| `arcane_nova.png` | Nova Arcanique |
| `soul_lance.png` | Lance d'Âme |

### Sceaux passifs (partagés)
| Fichier | Rôle |
| :--- | :--- |
| `seal.png` | Icône générique de sceau passif *(ou individuelles : `seal_haste.png`, `seal_reach.png`, `seal_magnet.png`, `seal_vitality.png`, `seal_swiftness.png`, `seal_might.png`)* |

*(Note : le chargeur accepte aussi `assets/sprites/icon_<id>.png` en secours.)*

---

## 3. Obstacles (`assets/obstacles/`)

Chaque entrée dans `"obstacles"` de `data/worlds.json` indique un nom de `"sprite"` libre. Format recommandé : **PNG transparent RGBA**.

- **Acte 1** : `building`, `greenhouse`, `tree`, `lake`, `skyscraper`, `skyscraper_2`, `skyscraper_3`, `subway_vent`, `street_lamp`, `taxi`, `westminster_palace`, `london_rowhouses`, `london_eye`, `westminster_bridge`, `thames_canal`, `palazzo`, `palazzo_vertical`, `st_mark_campanile`, `venice_bridge`, `gondola_pier`, `sagrada_familia`, `barcelona_rowhouses`, `palm_tree`
- **Acte 2** : `tokyo_temple`, `tokyo_rowhouses`, `tokyo_rowhouses_vertical`, `koi_pond`, `cherry_blossom`, `lantern_stone`, `hanok_wall`, `lantern_gate`, `lotus_pond`, `haetae_statue`, `bamboo_grove`, `rice_terrace`, `rice_terrace_vertical`, `stone_temple`, `golden_stupa`, `market_stall`, `bangkok_bridge`, `floating_boat`, `stone_shrine`, `ghat_pavilion`, `brazier`, `river_boat`
- **Acte 3** : `aztec_shrine`, `colonial_arch`, `mexico_fountain`, `candle_altar`, `marigold_shrine`, `christ_redeemer`, `favela_houses`, `cliff_rock`, `carnival_kiosk`, `palm_tree`, `inca_temple`, `sun_altar`, `inca_wall`, `inca_wall_vertical`, `boulder`, `great_pyramid`, `sphinx`, `pyramid`, `egyptian_colonnade`, `obelisk`, `koutoubia_minaret`, `riad_wall`, `souk_stall`, `courtyard_basin`
- **Acte 4** : `lighthouse`, `bo_kaap_houses`, `sea_cliff`, `tidal_pool`, `opera_house`, `harbor_arch`, `pier_post`, `sydney_ferry`, `kremlin_wall`, `onion_dome`, `frozen_fountain`, `snow_pine`, `parthenon`, `broken_wall`, `marble_column`, `olive_tree`, `hagia_sophia`, `dome_cistern`, `bosphorus_bridge`, `minaret_base`, `cypress`
- **Ossuaire des Miroirs** : `mirror_pillar`

---

## 4. Contours / Cadres style LoL (`assets/frames/`)

Optionnels — tant qu'ils sont absents, un cadre ornemental doré/fer forgé minimaliste est affiché par défaut.

| Fichier | Rôle | Taille conseillée |
| :--- | :--- | :--- |
| `<world_id>_border.png` *(ou générique `arena_border.png`)* | Contour décoratif superposé aux bords de l'arène | `3200×2400` (centre transparent) |
| `hud_frame.png` | Cadre d'écran ornemental affiché par-dessus le jeu pendant `RUN` | `1920×1080` ou `3840×2160` (centre transparent) |

---

## 5. Fonds / Arènes & Cinématiques (`assets/backgrounds/`)

Optionnels — si présents, ils remplacent le fond dessiné par défaut.

* **Villes normales (`playable_area`)** : `1600×1200` monde (`20×15` cases de `80 px`) + **3 cases décoratives (`240 px`) tout autour** = `2080×1680` monde.
* **Salle de boss (`mirror_ossuary`)** : `960×720` monde + bande décorative autour.
* **IDs de mondes** : `lyon`, `nyc`, `london`, `venice`, `barcelona`, `tokyo`, `seoul`, `bali_ubud`, `bangkok`, `varanasi`, `mexico_city`, `rio`, `cusco`, `cairo`, `marrakech`, `cape_town`, `sydney`, `moscow`, `athens`, `istanbul`, `mirror_ossuary`.

### Arènes & menus
| Fichier | Rôle | Taille conseillée |
| :--- | :--- | :--- |
| `<world_id>_arena.png` *(ex. `lyon_arena.png`, `mirror_ossuary_arena.png`)* | Carte complète incluant les 3 cases décoratives autour | `4160×3360` (ou `2080×1680`) |
| `hub_bg.png` | Antichambre de la Mort (`HUB`) | `1920×1080` ou `3840×2160` |
| `world_map_bg.png` | Fond de la Carte du Monde (`WORLD_MAP`) | `1920×1080` ou `3840×2160` |

### Arrière-plans des dialogues narratifs (`data/story.json`)
| Fichier | Scène |
| :--- | :--- |
| `story_sanctuary.png` | Dialogue d'introduction (`intro`) |
| `story_doubt.png` | Réflexion au 1/3 du jeu (`act_third`) |
| `story_suspicion.png` | Réflexion aux 2/3 du jeu (`act_two_thirds`) |
| `story_revelation.png` | Révélation avant l'Ossuaire (`ossuary_reveal`) |
| `story_confrontation.png` | Confrontation contre La Mort (`ossuary_confrontation`) |
| `story_paradise.png` | Épilogue — libération des âmes (`epilogue_paradise`) |
| `story_bg.png` | *(Optionnel)* Fallback commun si une scène n'a pas son propre PNG |

---

## 6. Sorts & Projectiles (`assets/spells/`)

Optionnels — si un PNG est absent, le jeu conserve l'effet vectoriel propre par défaut (pas de damier `NO PNG` en vol).
Les projectiles directionnels doivent être orientés **vers la droite** (ils pivotent automatiquement selon leur trajectoire).

| Fichier | Rôle |
| :--- | :--- |
| `arrow.png` | Flèches (Arc Spectral, Pluie de Flèches) |
| `ofuda.png` | Talismans / esprits à tête chercheuse (Ofuda, Faucon Spectral) |
| `chain.png` | Traits perforants (Chaînes d'Exorcisme, Lance d'Âme) |
| `cannon_orb.png` | Orbes explosifs par défaut *(ou dédiés : `chastise_cannon.png`, `arcane_nova.png`)* |
| `enemy_orb.png` | Orbes tirés par les boss |
| `slash.png` | Coup en arc par défaut *(ou dédiés : `spectral_scythe.png`, `iron_gauntlets.png`)* |
| `pulse.png` | Onde circulaire par défaut *(ou dédiés : `censer.png`, `ground_slam.png`)* |
| `explosion.png` | Explosion d'impact par défaut *(ou dédiées : `chastise_cannon_explosion.png`, `arcane_nova_explosion.png`)* |
| `dash.png` | Onde de choc au déclenchement du dash |

---

## 7. Audio (`assets/audio/`)

Le jeu est **silencieux sans erreur** si les fichiers sont absents. Touche **`M`** en jeu pour couper/réactiver le son.
*(Note : les petits bips de voix lors du défilement des dialogues sont synthétisés directement en Web Audio API et suivent le volume des effets.)*

### Bruitages — `assets/audio/sfx/` (`.wav` ou `.ogg`)
| Fichier | Déclencheur |
| :--- | :--- |
| `bow.wav` / `.ogg` | Tir de l'Arc / flèches *(retombe sur `projectile` si absent)* |
| `scythe.wav` / `.ogg` | Coup de Faux / mêlée |
| `projectile.wav` / `.ogg` | Tir d'arme à projectile / onde |
| `dash.wav` / `.ogg` | Dash du joueur (`Espace`) |
| `hit.wav` / `.ogg` | Ennemi touché (anti-spam intégré) |
| `soul.wav` / `.ogg` | Âme collectée (anti-spam intégré) |
| `level_up.wav` / `.ogg` | Montée de niveau |
| `card_select.wav` / `.ogg` | Choix d'une carte d'upgrade |
| `chest_heal.wav` / `.ogg` | Coffre de soin ouvert |
| `chest_ambush.wav` / `.ogg` | Coffre piégé (embuscade) |
| `corpse_recover.wav` / `.ogg` | Dépouille récupérée |
| `boss_spawn.wav` / `.ogg` | Apparition / changement de phase du boss |
| `player_hurt.wav` / `.ogg` | Dégâts subis par le joueur |
| `victory.wav` / `.ogg` | Victoire |
| `defeat.wav` / `.ogg` | Défaite |

### Musiques — `assets/audio/music/` (`.ogg`, `.mp3` ou `.wav`, jouées en boucle)
| Fichier | Écran |
| :--- | :--- |
| `hub.ogg` | Antichambre de la Mort & Carte du Monde |
| `<world_id>.ogg` *(ex. `lyon.ogg`, `tokyo.ogg`, `mirror_ossuary.ogg`)* | Musique dédiée par niveau |
