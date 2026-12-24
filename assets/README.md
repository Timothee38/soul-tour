# Guide des Assets — Soul Tour

Le serveur (`src/soul_tour/server.py`) scanne **récursivement** les sous-dossiers de `assets/` au démarrage via `scan_asset_manifest()`. Tu peux ranger tes PNG dans n'importe quel sous-dossier de leur catégorie : **le nom du fichier (`stem`) suffit** pour que le client Web le trouve automatiquement.

> Après ajout/remplacement d'un asset, redémarre le serveur Python (pour régénérer `asset_manifest` et `obstacle_bounds`) puis fais **`Ctrl + F5`** dans le navigateur.

---

## État global des assets

| Catégorie | Dossier | État |
|---|---|---|
| Fonds d'arènes | `assets/backgrounds/arenas/` | ✅ **21/21** présentes |
| Fonds UI / Histoire | `assets/backgrounds/ui/` | 🟡 `hub_bg`, `world_map_bg`, `story_paradise` présents (5 `story_*.png` optionnels) |
| Sprites joueurs | `assets/sprites/players/` | ✅ **3/3** classes (`archer`, `brawler`, `mage`) |
| Sprites ennemis | `assets/sprites/enemies/` | ✅ **5/5** (`wisp`, `shade_runner`, `bell_stalker`, `lantern_brute`, `mirror_elite`) |
| Sprites boss | `assets/sprites/bosses/` | ✅ **21/21** boss + `death` + `boss_mirror_ossuary_p2`/`p3` |
| Props | `assets/sprites/props/` | ✅ **3/3** (`chest`, `corpse`, `soul`) |
| Icônes armes | `assets/icons/weapons/` | ✅ **12/12** présentes |
| Icônes sceaux | `assets/icons/seals/` | ✅ **6/6** présentes |
| Sprites de sorts | `assets/spells/` | ✅ **12/12** présents |
| Obstacles | `assets/obstacles/` | ✅ **91 PNG** rangés par acte & ville (`shared/`, `act1..4/<ville>/`, `ossuary/`, `extra/`) |
| Cadres LoL | `assets/frames/` | ⚪ Optionnel (vide) |
| **Musiques** | `assets/audio/music/` | 🟡 **9/22** présentes (**13 villes manquantes**) |
| **Effets sonores (SFX)** | `assets/audio/sfx/` | 🔴 **À faire** (dossier vide — fallback Web Audio actif) |

---

## 1. Musiques (`assets/audio/music/`) — Priorité restante

Format : **`.mp3`** en boucle douce.

### Déjà présentes (9)
- `hub.mp3`
- `lyon.mp3`, `nyc.mp3`, `london.mp3`, `venice.mp3`, `barcelona.mp3` *(Acte 1 complet ✅)*
- `tokyo.mp3`, `seoul.mp3`
- `mirror_ossuary.mp3`

### À ajouter (13)
- **Acte 2** : `bali_ubud.mp3`, `bangkok.mp3`, `varanasi.mp3`
- **Acte 3** : `mexico_city.mp3`, `rio.mp3`, `cusco.mp3`, `cairo.mp3`, `marrakech.mp3`
- **Acte 4** : `cape_town.mp3`, `sydney.mp3`, `moscow.mp3`, `athens.mp3`, `istanbul.mp3`

---

## 2. Effets sonores (`assets/audio/sfx/`) — Priorité restante

Format : **`.ogg`** ou **`.wav`** (le client Web utilise automatiquement un synthétiseur Web Audio si le fichier est absent).

| Fichier | Usage |
|---|---|
| `scythe.ogg` | Coup de faux / mêlée (`arc_slash`) |
| `bow.ogg` | Tir à l'arc (`bow_arrow`) |
| `projectile.ogg` | Tir de sort / talisman / canon |
| `hit.ogg` | Impact sur un ennemi |
| `soul.ogg` | Ramassage d'âme XP |
| `dash.ogg` | Dash du joueur (`Espace`) |
| `player_hurt.ogg` | Dégâts subis |
| `level_up.ogg` | Montée de niveau |
| `card_select.ogg` | Sélection d'une carte |
| `boss_spawn.ogg` | Apparition / transition de phase d'un boss |
| `boss_death.ogg` | Explosion finale du boss *(optionnel)* |
| `corpse_recover.ogg` | Récupération de dépouille |
| `chest_heal.ogg` | Coffre de soin |
| `chest_ambush.ogg` | Coffre piégé |
| `victory.ogg` | Victoire |
| `defeat.ogg` | Défaite |

---

## 3. Organisation des dossiers PNG

### `backgrounds/`
- `arenas/` : `<world_id>_arena.png` (21 arènes en 4:3)
- `ui/` : `hub_bg.png`, `world_map_bg.png`, `story_paradise.png` *(optionnels : `story_sanctuary.png`, `story_doubt.png`, `story_suspicion.png`, `story_revelation.png`, `story_confrontation.png`, ou fallback `story_bg.png`)*

### `sprites/`
*(Accepte un sprite unique `<nom>.png` ou une paire animée `<nom>_0.png` + `<nom>_1.png`.)*
- `players/` : `player_archer.png`, `player_brawler.png`, `player_mage.png`
- `enemies/` : `wisp.png`, `shade_runner.png`, `bell_stalker.png`, `lantern_brute.png`, `mirror_elite.png`
- `bosses/` : `death.png`, `boss_<world_id>.png` (20 villes), `boss_mirror_ossuary_p2.png`, `boss_mirror_ossuary_p3.png`
- `props/` : `chest.png`, `corpse.png`, `soul.png`

### `icons/`
- `weapons/` : `soul_bow`, `arrow_volley`, `exorcism_chains`, `spirit_hawk`, `spectral_scythe`, `iron_gauntlets`, `ground_slam`, `chastise_cannon`, `ofuda`, `censer`, `arcane_nova`, `soul_lance`
- `seals/` : `seal_haste`, `seal_reach`, `seal_magnet`, `seal_vitality`, `seal_swiftness`, `seal_might`

### `spells/`
Sprites de projectiles et effets d'impact/zone : `arrow`, `ofuda`, `chain`, `chastise_cannon`, `chastise_cannon_explosion`, `censer`, `arcane_nova`, `enemy_orb`, `slash`, `pulse`, `explosion`, `dash`.

### `obstacles/`
Rangement par acte & ville (les hitboxes sont automatiquement ajustées sur les pixels opaques par `src/soul_tour/render/asset_bounds.py`) :
- `shared/` : obstacles utilisés sur plusieurs cartes (`tree`, `palm_tree`, `street_lamp`, `koi_pond`, `cliff_rock`)
- `act1/` : `lyon/`, `nyc/`, `london/`, `venice/`, `barcelona/`
- `act2/` : `tokyo/`, `seoul/`, `bali_ubud/`, `bangkok/`, `varanasi/`
- `act3/` : `mexico_city/`, `rio/`, `cusco/`, `cairo/`, `marrakech/`
- `act4/` : `cape_town/`, `sydney/`, `moscow/`, `athens/`, `istanbul/`
- `ossuary/` : `mirror_pillar.png`
- `extra/` : sprites conservés en réserve non placés actuellement (`bo_kaap_houses`, `sea_cliff`, `tidal_pool`)

### `frames/` *(optionnel)*
- `arena_border.png` ou `<world_id>_border.png` : bordure ornementale style LoL autour de la zone jouable
- `hud_frame.png` : cadre décoratif autour de l'écran en jeu
