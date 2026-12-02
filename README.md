# JORAAT CHIFAE

Plateforme d'accès aux soins : trouver l'établissement de santé qui offre le service
recherché, s'y rendre, signaler un problème et donner son avis. Région pilote :
Tanger-Tétouan-Al Hoceïma.

Trois espaces reliés à un backend et à une base de données communs :

| Espace | Pour qui | Forme |
|---|---|---|
| **Patient** | les citoyens | application mobile (Flutter) |
| **Staff** | le personnel des établissements | portail web |
| **HCP** | la planification territoriale | portail web décisionnel |

Les règles fonctionnelles décidées par l'équipe sont dans [`docs/decisions.md`](docs/decisions.md).

## Organisation du dépôt

```
joraat-chifae/
├── backend/                 API FastAPI
│   └── app/main.py
├── database/
│   ├── data/
│   │   ├── raw/             données sources (data.gov, OSM, Google Maps, services, horaires)
│   │   ├── processed/       données nettoyées et géocodées
│   │   └── cache/           réponses Nominatim gardées en mémoire
│   ├── db/                  base SQLite joraat_chifae.db
│   ├── docs/                documentation de chaque étape
│   ├── schema/schema.sql    structure de la base
│   └── scripts/             scripts numérotés, à lancer dans l'ordre
└── docs/
    └── decisions.md         décisions de conception (toute l'équipe)
```

## Les scripts de la base de données

| Scripts | Étape | Documentation |
|---|---|---|
| 01 à 10 | Exploration, qualité, nettoyage et filtrage région des fichiers data.gov (ESSP et hôpitaux) | — |
| 11 à 15 | Création de la base, import des 323 établissements, vérifications | — |
| 16 à 18 | Géocodage : positions GPS (OpenStreetMap, Nominatim, Google Maps) | [`geocodage.md`](database/docs/geocodage.md) |
| 19 | Import des positions et de leur fiabilité dans la base | [`geocodage.md`](database/docs/geocodage.md) |
| 20 | Catalogue des services et offre par catégorie d'établissement | [`services.md`](database/docs/services.md) |
| 21 | Données de test fictives (staff, statuts, réclamations, avis) | [`donnees_test.md`](database/docs/donnees_test.md) |
| 22 | Horaires d'ouverture et services 24h/24 | [`horaires.md`](database/docs/horaires.md) |

### Reconstruire la base depuis zéro

```powershell
cd database
python scripts/11_create_database.py
python scripts/14_import_data.py
python scripts/19_import_geolocations.py
python scripts/20_seed_services.py
python scripts/21_seed_test_data.py
python scripts/22_seed_opening_hours.py
python scripts/15_verify_import.py
```

Les scripts 16 à 18 (géocodage) ne sont à relancer que pour refaire le calcul des positions.

### Modifier les données de référence

Les services, les horaires et les exceptions se modifient dans les fichiers CSV de
`database/data/raw/`, avec VS Code (pas Excel), puis on relance le script concerné.
Chaque script vérifie les fichiers avant de toucher à la base et refuse les erreurs.

**Ne jamais renommer ni supprimer un `service_code` existant.**

## Le backend

```powershell
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Documentation interactive de l'API : http://127.0.0.1:8000/docs

## Travailler à plusieurs

- La branche `main` est protégée : toute modification passe par une Pull Request relue.
- Chacune travaille sur sa propre branche (`git checkout -b nom-de-l-etape`).
- Avant de fusionner, tester la branche sur une copie de la base.
