# ADR-004 — Bibliothèque d'assets PNG avec placeholders et audio optionnel

* **Statut** : Accepté
* **Date** : 2026-12-23

## Contexte
L'auteur souhaite produire sa propre bibliothèque d'assets (PNG et bruitages/musiques) sans dépendre de formes procédurales définitives générées en Python, tout en gardant le jeu jouable immédiatement à chaque étape.

## Décision
1. **Arborescence `assets/` documentée** (`assets/README.md`) :
   * `assets/sprites/` : entités (`player`, `wisp`, `shade_runner`, `bell_stalker`, `lantern_brute`, `boss_lyon`, `corpse`, `soul`, `chest`), paire `_0`/`_1` ou fichier unique.
   * `assets/icons/` : armes (`soul_bow`, `spectral_scythe`, `ofuda`, `exorcism_chains`, `censer`, `chastise_cannon`) et sceaux (`seal`).
   * `assets/obstacles/` : sprites d'obstacles référencés librement par `worlds.json` (`building`, `tree`, `river`, etc.).
   * `assets/frames/` : contours d'arène et cadre d'écran HUD.
   * `assets/backgrounds/` : fonds complets optionnels (`lyon_arena`, `hub_bg`, `world_map_bg`).
   * `assets/audio/sfx/` (`.wav`, `.ogg`) et `assets/audio/music/` (`.ogg`, `.mp3`, `.wav`).
2. **Fallback minimaliste explicite** : tout PNG absent produit un placeholder damier magenta/gris + bordure + étiquette `NO PNG <nom>` (respectant la forme `circle`/`ellipse`/`rect` pour les obstacles). `SpriteBank.missing_assets` trace la liste exacte des fichiers manquants.
3. **Audio optionnel découplé** (`render/audio.py`) :
   * Initialisation `pygame.mixer` tolérante aux erreurs (aucun crash sans périphérique audio ou en mode `dummy`).
   * Déclenchement par file d'événements headless (`sim.events` / `sim.consume_events()`), anti-spam sur `hit` et `soul`, fallback `bow` → `projectile`.
   * Fade-out (`0.45 s`) / fade-in (`0.70 s`) non bloquant via `AudioManager.update(dt)`.
   * **Musique `hub` partagée** entre `HUB`, `WORLD_MAP` et `SETTINGS` sans coupure.
   * Contrôle en direct des volumes musique/effets et touche mute (`M`, remappable).

## Conséquences
* **+** Remplacement progressif des assets par simple dépôt de fichiers.
* **+** Visibilité immédiate des sprites restant à créer.
* **−** L'apparence par défaut avec damiers est volontairement brute tant que `assets/` n'est pas rempli.
