# Architecture Decision Records (ADR) — Soul Tour

Ce dossier regroupe les décisions d'architecture et de conception verrouillées pour **Soul Tour** (MVP V1).

## Index des ADR

| ID | Titre | Statut | Date |
| :--- | :--- | :--- | :--- |
| [ADR-001](ADR-001-headless-sim-and-fixed-timestep.md) | Simulation headless, timestep fixe et préparation réseau | Accepté | 2026-12-23 |
| [ADR-002](ADR-002-data-driven-content-and-obstacles.md) | Contenu data-driven JSON, obstacles génériques et coffres | Accepté | 2026-12-23 |
| [ADR-003](ADR-003-native-hd-rendering-and-transitions.md) | Rendu natif HD (1080p/4K), transitions animées et cadres | Accepté | 2026-12-23 |
| [ADR-004](ADR-004-png-asset-library-and-optional-audio.md) | Bibliothèque d'assets PNG avec placeholders et audio optionnel | Accepté | 2026-12-23 |
| [ADR-005](ADR-005-gameplay-loop-difficulty-and-persistence.md) | Boucle de gameplay, visée souris, difficulté et persistance | Accepté | 2026-12-23 |
| [ADR-006](ADR-006-dual-licensing-and-ip.md) | Double licence et protection de la propriété intellectuelle | Accepté | 2026-12-23 |
| [ADR-007](ADR-007-web-client-and-lan-multiplayer.md) | Client Web HTML5 Canvas unique et multijoueur LAN autoritaire | Accepté | 2026-12-23 |
| [ADR-008](ADR-008-v2-world-economy-and-mirror-ossuary.md) | V2 : Économie d'achat de mondes et L'Ossuaire des Miroirs | Accepté | 2026-12-23 |

## Conventions
* Un fichier par décision majeure : `ADR-XXX-slug.md`.
* Format léger : **Statut**, **Contexte**, **Décision**, **Conséquences**.
* Lorsqu'une décision évolue, créer un nouvel ADR qui remplace l'ancien (*Supersedes*) plutôt que d'effacer l'historique.
