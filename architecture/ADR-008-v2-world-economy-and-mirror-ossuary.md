# ADR-008 — V2 : Économie d'achat de mondes et « L'Ossuaire des Miroirs »

* **Statut** : Accepté
* **Date** : 2026-12-23

## Contexte
Pour lancer la **V2** sans dupliquer les définitions de vagues, d'ennemis ou de coffres sur 20+ fichiers, les âmes collectées dans la **Lanterne** doivent servir à acheter les villes progressivement jusqu'au déblocage du monde secret final.

## Décision
1. **`world_defaults` partagé dans `data/worlds.json`** (`schema_version: 3`) :
   * `find_world_config(worlds_data, world_id)` fusionne `world_defaults` avec les clés spécifiques de chaque ville et adapte automatiquement le nom du boss si aucun bloc `boss` dédié n'est défini.
   * Toutes les 20 villes deviennent ainsi immédiatement jouables sans duplication.
2. **Achat de mondes via la Lanterne** :
   * Chaque ville porte un `unlock_cost` progressif par acte (`0` pour Lyon, `30–75` Acte 1, `100–180` Acte 2, `220–340` Acte 3, `400–560` Acte 4).
   * `SaveState.purchase_world(...)` vérifie le solde, déduit les âmes, débloque la ville et sauvegarde via `server.py` (action hôte `buy_world`).
   * Gains d'âmes persistés : `victory_souls_reward + âmes du run` en cas de victoire, et `âmes du run // 2` en cas de défaite pour assurer une progression régulière.
3. **Monde secret final : *L'Ossuaire des Miroirs* (`mirror_ossuary`)** :
   * Caché (`hidden: true`, `off_map: true`, `unlock_condition: "unlock_all_cities"`).
   * Se débloque **automatiquement** via `SaveState.check_secret_unlocks(...)` dès que les 20 villes sont débloquées.
   * Ambiance verre noir et lanternes (`palette` dédiée, reflets pourpres/argentés, 4 piliers `mirror_pillar`, boss **Le Maître des Reflets**).

## Conséquences
* **+** Zero duplication JSON/Python pour rendre les 20 villes + le monde secret jouables.
* **+** Boucle de méta-progression complète (courir → récolter des âmes → débloquer des villes → ouvrir l'Ossuaire).
* **−** Les villes V2 partagent pour l'instant le même pool de vagues par défaut en attendant leurs ennemis et boss propres.
