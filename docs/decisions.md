# Décisions de conception — JORAAT CHIFAE

Ce document consigne les règles fonctionnelles décidées pour l'application. Il sert de
référence commune à toute l'équipe : base de données, backend, application Patient,
portails Staff et HCP. Toute modification d'une décision doit être faite ici, par
Pull Request.

Statuts : **décidé** (validé par l'équipe) · **proposé** (recommandation par défaut, à confirmer).

## Décisions

| # | Sujet | Décision | Statut | Date |
|---|---|---|---|---|
| D1 | Compte patient | Aucun compte pour chercher un service et naviguer. Compte obligatoire (téléphone ou email) pour faire une réclamation ou laisser un avis, afin de suivre la réclamation et de limiter les faux avis. | décidé | 01/12/2026 |
| D2 | Service sans déclaration du staff | Afficher « offre habituelle, non confirmée », jamais « disponible ». La base renvoie l'état `non_declare`. | décidé | 30/11/2026 |
| D3 | Distance | Temps de trajet **par la route**, pas à vol d'oiseau. Filtre rapide à vol d'oiseau dans la base, puis calcul des temps de trajet sur les établissements les plus proches. Pour le HCP, temps commune → établissement le plus proche calculés à l'avance. | décidé | 01/12/2026 |
| D4 | Position approximative | Afficher une zone plutôt qu'un point. Itinéraire jusqu'au village avec avertissement si la position est faible ; pas d'itinéraire si elle est très faible. La fiabilité vient de `physical_locations.geo_confidence`. | proposé | — |
| D5 | Visibilité | Avis publics (note et commentaire, sans nom du patient). Réclamations privées : visibles par le patient, le staff de l'établissement concerné et, sous forme agrégée, le HCP. | proposé | — |
| D6 | Modération des avis | Filtre des insultes et possibilité pour le staff de signaler un avis abusif. | proposé | — |
| D7 | Note moyenne | Affichée à partir de 3 avis ; en dessous : « pas encore assez d'avis ». Même principe de seuil minimal pour les indicateurs HCP. | proposé | — |
| D8 | Comptes staff | Créés par un administrateur (Direction régionale ou équipe projet), pas d'inscription libre. Chaque compte est rattaché à un seul établissement. Rôle `responsable` : valide et gère ; rôle `agent` : met à jour. | décidé | 01/12/2026 |
| D9 | Urgences vitales | Bouton visible « Urgence vitale ? Appelez les secours » sur l'écran d'accueil. L'application ne doit jamais retarder un appel d'urgence. | proposé | — |
| D10 | Horaires d'ouverture | Ajouter les horaires d'ouverture : par défaut selon la catégorie, avec des exceptions par établissement et des services ouverts 24 h/24 (urgences, accouchement). L'application ne doit pas orienter vers un établissement fermé sans le signaler. | décidé | 01/12/2026 |
| D11 | Langues | Arabe et français au minimum, avec affichage de droite à gauche pour l'arabe. Libellés des services traduits dans le catalogue. | proposé | — |
| D12 | Hors connexion | Garder en mémoire la dernière liste d'établissements consultée (version 2). | proposé | — |
| D13 | Outil de calcul des trajets | Prototype : OpenRouteService (service en ligne, clé API). Mise en service : OSRM installé sur le serveur, avec la carte routière du Maroc issue d'OpenStreetMap. Le backend permet de passer de l'un à l'autre. | proposé | — |

## Conséquences sur la base de données

| Décision | Changement prévu |
|---|---|
| D1 | Table des comptes patients ; les réclamations et avis sont rattachés à un compte. |
| D3 | Table des temps de trajet commune → établissement, par service (pour le HCP). |
| D8 | Table des administrateurs ; la création de comptes staff passe par eux. |
| D10 | Tables des horaires : par catégorie, exceptions par établissement, services 24 h/24. |

## Règles déjà en place (rappel)

- Les `service_code` ne sont jamais renommés ni supprimés (contrôlé par le script 20).
- Les CSV de services changent de contenu, jamais de structure (contrôlé par le script 20).
- Les données de test sont marquées `@test.joraat-chifae.ma` et `TEST-P…`, et se suppriment
  avec `python scripts/21_seed_test_data.py --supprimer`.
- Personne ne pousse directement sur `main` : tout passe par une Pull Request.
