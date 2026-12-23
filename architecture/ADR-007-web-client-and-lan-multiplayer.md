# ADR-007 — Client Web HTML5 Canvas unique et multijoueur LAN autoritaire

* **Statut** : Accepté *(remplace la partie rendu Pygame de [ADR-003](ADR-003-native-hd-rendering-and-transitions.md))*
* **Date** : 2026-12-23

## Contexte
Pour permettre à l'hôte de jouer facilement en multijoueur local (LAN) sans distribuer d'exécutable ni imposer d'installation Python aux autres joueurs, l'interface desktop `pygame-ce` est remplacée par un **client Web unique** servi directement par le processus Python de l'hôte.

## Décision
1. **Serveur autoritaire Python (`aiohttp`)** (`src/soul_tour/server.py`) :
   * Sert le client statique (`src/soul_tour/web/`), la bibliothèque d'assets (`/assets/`), `/api/bootstrap` et le WebSocket temps réel (`/ws`).
   * Exécute la simulation headless existante (`sim/`) à 60 Hz sans réécriture et diffuse l'état à ~30 Hz (1 à 4 joueurs).
   * Affiche l'URL LAN (`http://<IP_LOCALE>:8000`) et ouvre automatiquement le navigateur de l'hôte (`--no-browser` disponible).
2. **Client Web HD sans build JS** (`src/soul_tour/web/`) :
   * HTML5 Canvas natif avec `devicePixelRatio` (net en 1080p/4K), ES modules, zéro bundler.
   * Conserve intégralement les fonctionnalités : placeholders `NO PNG`, audio optionnel avec fade-in/out et musique `hub` partagée, transitions `fade` / `map_zoom` / `iris`, obstacles et cadres style LoL, visée souris, *Arc Spectral*, coffres, Paramètres (`localStorage` + sync hôte pour difficulté).
3. **Règles multijoueur coop (2–4 joueurs)** :
   * **XP partagée sans pause** : en solo (1 joueur), le jeu se met en pause sur le modal 3 cartes ; en multi (≥ 2 joueurs), la partie continue et chaque joueur choisit ses propres 3 cartes dans un bandeau non bloquant en bas d'écran (`1`/`2`/`3` ou clic).
   * **Réapparition automatique après 15 s** : un joueur tombé réapparaît près d'un allié vivant (70 % PV, 2 s d'invulnérabilité). Le Game Over + *Corpserun* ne se déclenchent que si toute l'équipe est à terre simultanément.

## Conséquences
* **+** Un seul moteur de rendu à maintenir pour le solo et le multijoueur LAN.
* **+** Les invités n'ont qu'à ouvrir un navigateur sur le Wi-Fi / LAN local.
* **+** `pygame-ce` retiré des dépendances ; `aiohttp` suffit pour HTTP + WebSocket.
* **−** La bande passante JSON à 30 Hz devra éventuellement être optimisée (deltas / compression) si le nombre d'entités ou de joueurs augmente fortement.
