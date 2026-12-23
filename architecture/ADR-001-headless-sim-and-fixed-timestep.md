# ADR-001 — Simulation headless, timestep fixe et préparation réseau

* **Statut** : Accepté
* **Date** : 2026-12-23

## Contexte
Soul Tour est un *Bullet Heaven* / *Survivors-like* en Python 3.11+ (`pygame-ce`) qui doit :
* rester testable automatiquement sans fenêtre graphique,
* conserver un comportement physique déterministe quel que soit le taux de rafraîchissement,
* préparer un futur mode multijoueur *self-hosted* sans sur-ingénierie en V1.

## Décision
1. **Séparation stricte `sim/` vs `render/`** : aucun module sous `src/soul_tour/sim/` ou `src/soul_tour/net/` ne doit importer `pygame`. Cet invariant est vérifié automatiquement par test AST (`test_sim_and_net_never_import_pygame`).
2. **Timestep fixe clampé** : `WorldSim.update(dt, inp)` accumule un `dt` clampé (`MAX_DT = 0.05`) et exécute des ticks fixes (`FIXED_DT = 1/60`).
3. **Grille spatiale** : les collisions projectiles/arcs/ondes contre les ennemis utilisent `SpatialGrid` (`cell_size = 64.0`) dans `sim/combat.py` pour limiter le coût en Python pur.
4. **Squelette réseau minimal** : `src/soul_tour/net/protocol.py` définit uniquement des dataclasses sérialisables JSON (`PlayerInputPacket`, `EntitySnapshot`, `WorldSnapshot`) et `snapshot_from_sim(sim)`.

## Conséquences
* **+** Tests *headless* ultra-rapides (`pytest` < 0.2 s).
* **+** Simulation reproductible et prête pour un futur serveur autoritaire (WebSockets ou UDP).
* **−** Nécessite de passer par des structures légères (ex. bus `sim.events` / `consume_events()`) pour notifier l'audio ou le rendu.
