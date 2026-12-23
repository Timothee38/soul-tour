# ADR-003 — Rendu natif HD (1080p/4K), transitions animées et cadres

* **Statut** : Accepté
* **Date** : 2026-12-23

## Contexte
Un premier prototype upscalait un canvas virtuel `480×270`. À l'usage sur écran HD/4K, les textes et sprites paraissaient flous ou trop grossiers, et les changements d'écran étaient secs.

## Décision
1. **Rendu natif adaptatif** : suppression du canvas `480×270`. Tous les textes, le HUD, les 3 cartes, l'Antichambre (`HUB`), la Carte du Monde (`WORLD_MAP`) et le menu Paramètres (`SETTINGS`) sont rendus directement à la résolution native de la fenêtre avec des polices antialiasées dimensionnées selon `height / 1080.0`.
2. **DPI awareness & plein écran** : activation de `SetProcessDpiAwareness(2)` sous Windows (hors `SDL_VIDEODRIVER=dummy`), fenêtre initiale jusqu'à `1920×1080` redimensionnable jusqu'en 4K, et bascule plein écran (`F11`, remappable).
3. **Arène zoomée & cache de scale** : `zoom = screen_h / 340.0` pour conserver un champ de vision constant en 720p/1080p/4K ; texture d'arène pré-rendue en `2×` (`3200×2400`) ; mise en cache des sprites redimensionnés (`SpriteBank.get_scaled`).
4. **Transitions animées** (`render/transitions.py`) :
   * `fade` entre `HUB`, `WORLD_MAP` et `SETTINGS`.
   * `map_zoom` centré sur le nœud de Lyon lors du lancement d'une run depuis la carte.
   * `iris` circulaire centré sur le joueur en sortie/rejouer d'une run (implémenté avec un masque opaque + colorkey magenta pour rapidité et compatibilité SDL).
5. **Contours / cadres style LoL** : support d'overlays optionnels dans `assets/frames/` (`<world_id>_border.png` / `arena_border.png` et `hud_frame.png`), avec un fallback élégant fer forgé & filets dorés aux angles.

## Conséquences
* **+** Textes et HUD parfaitement nets en 1080p et 4K.
* **+** Navigation fluide et lisible entre les écrans.
* **−** Coût de blit supérieur en 4K (atténué par les caches de sprites et de fonds).
