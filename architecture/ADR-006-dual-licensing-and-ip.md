# ADR-006 — Double licence et protection de la propriété intellectuelle

* **Statut** : Accepté
* **Date** : 2026-12-23

## Contexte
Soul Tour est un projet *source-available* ouvert à l'apprentissage, aux forks non commerciaux et au *self-hosting*, tout en protégeant l'identité, le lore, les dialogues et les assets originaux de l'auteur.

## Décision
Adopter une **double licence** formalisée dans `LICENSE` et `README.md` :
* **Code source (`src/`, `tests/`)** : **PolyForm Noncommercial License 1.0.0** (consultation, modification, fork et *self-hosting* non commerciaux autorisés ; vente commerciale interdite).
* **Assets, données narratives et identité (`assets/`, `data/`, nom *Soul Tour*, lore, dialogues)** : **Tous droits réservés (All Rights Reserved)**.

## Conséquences
* **+** Clarté juridique sur ce qui peut être réutilisé ou non.
* **−** Aucune dépendance externe incompatible ni asset propriétaire sous licence tierce ne doit être introduit dans le dépôt.
* *(Dette mineure)* : `pyproject.toml` utilise `project.license = { file = "LICENSE" }`, à migrer vers une syntaxe `project.license-files` avant février 2027 pour supprimer l'avertissement `setuptools`.
