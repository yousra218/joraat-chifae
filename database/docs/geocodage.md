# Géocodage des établissements de santé (région TTA)

Objectif : ajouter une **latitude** et une **longitude** à chacun des 323 établissements
(299 ESSP + 24 hôpitaux) issus de data.gov.ma, nettoyés par les scripts 01 à 15.

## Démarche en un schéma

```mermaid
flowchart TD
    A["Établissement de santé<br/>nom, commune, province"] --> B["1. Situer la commune<br/>(Nominatim) → zone de recherche"]
    B --> C1["OpenStreetMap<br/>script 16"]
    B --> C2["Nominatim<br/>recherche par nom"]
    B --> C3["Google Maps<br/>relevés triés par le script 16b"]
    C1 --> D["2. Comparer<br/>garder la meilleure confiance"]
    C2 --> D
    C3 --> D
    D -. rien trouvé .-> F["Centre de la commune<br/>(confiance faible)"]
    D --> E["3. Corrections manuelles<br/>toujours prioritaires"]
    F --> E
    E --> G["Position finale + carte de contrôle<br/>script 18"]
```

## Étapes et scripts

| Étape | Script | Ce qu'il fait | Produit |
|---|---|---|---|
| 1 | `16_fetch_osm_health.py` | Télécharge tous les établissements de santé connus d'OpenStreetMap dans la région | `data/raw/osm/osm_health_tta.json` |
| 2 | *(recherches Google Maps)* | Chaque établissement a été cherché une fois sur Google Maps ; le résultat a été relevé | `data/raw/google_maps/google_maps_raw.csv` |
| 3 | `16b_classify_google_maps.py` | Trie les relevés Google : garde les fiables, rejette le reste | `data/raw/geocoding_google.csv` |
| 4 | `17_geocode_establishments.py` | Situe chaque commune, cherche dans OSM puis Nominatim, compare avec Google, applique les corrections manuelles | `data/processed/*_tta_geocoded.csv`, `geocoding_review.csv` |
| 5 | `18_verify_geocoding.py` | Contrôles qualité et carte | `data/processed/geocoding_map.html` |

## Niveaux de confiance

| Confiance | Signification |
|---|---|
| `haute` | bâtiment exact, trouvé avec le bon nom |
| `moyenne` | probablement le bon bâtiment (nom proche, générique ou en arabe) |
| `faible` | position du village ou du centre de la commune |
| `tres_faible` | centre de la province (commune introuvable) |

Pour chaque établissement, le script 17 garde la source qui a la **meilleure confiance**.
Ordre de priorité à confiance égale : OpenStreetMap, puis Nominatim, puis Google Maps.
Les corrections manuelles (`data/raw/geocoding_overrides.csv`) passent avant tout.

## Garde-fous

- **Zone de recherche** : un résultat n'est accepté que s'il est proche de la commune
  (8 km en ville et 20 km à la campagne pour OSM ; 12 km et 30 km pour Google Maps).
  Ça évite les homonymes : il existe un « Taghazout » près d'Agadir, et un hôpital
  « Houmane El Fetouaki » à Tiznit.
- **Établissements privés exclus** : cliniques, cabinets, pharmacies et laboratoires
  d'analyses ne sont jamais retenus.
- **Résultats périmés** : quand Google ne trouve rien, la page garde le résultat
  précédent. Le script 16b détecte ces doublons et les écarte.
- **Mohamed V et Mohammed VI** ne sont jamais confondus : un chiffre différent dans
  le nom bloque la correspondance.

## Recherches Google Maps : comment elles ont été faites

- Requête type : `Centre de santé <nom> <commune> <province> Maroc` (ou `Dispensaire`,
  `Hôpital` selon la catégorie). Toutes les requêtes sont dans
  `data/raw/google_maps/google_maps_queries.csv`.
- Pour chaque recherche, on a relevé soit la fiche ouverte par Google (`fiche`),
  soit le premier résultat de la liste (`liste`), avec son nom et sa position.
- Date des recherches : 30/11/2026.
- 4 cas ont été vérifiés à la main (hôpitaux du campus CHU de Tanger et hôpital
  psychiatrique de Tétouan). Ils sont listés dans `MANUAL`, dans le script 16b.

Résultat du tri sur 317 sites : 70 en confiance haute, 45 moyenne, 34 faible,
162 rejetés.

## Limites connues

- Les **centres de santé et dispensaires ruraux** sont peu présents sur OpenStreetMap
  comme sur Google Maps. Beaucoup restent placés au centre de leur commune.
- Une confiance `haute` signifie que le nom correspond, pas qu'une personne a vérifié
  le bâtiment sur place.
- Les positions dépendent de l'état d'OSM et de Google à la date des recherches.

## Corriger un point à la main

1. Ouvrir `data/processed/geocoding_review.csv` : il liste les lignes à vérifier, avec un lien Google Maps.
2. Trouver le bon bâtiment (la vue satellite aide), faire un clic droit et copier « lat, lon ».
3. Ajouter une ligne dans `data/raw/geocoding_overrides.csv` :
   `essp,22,35.1302,-4.3511,vérifié sur Google Maps`
4. Relancer les scripts 17 puis 18.

## Tout reproduire

```powershell
cd database
pip install requests pandas
$env:NOMINATIM_EMAIL = "vous@exemple.com"
python scripts/16_fetch_osm_health.py          # déjà fait : instantané versionné
python scripts/16b_classify_google_maps.py
python scripts/17_geocode_establishments.py
python scripts/18_verify_geocoding.py
```

## Licences

- Données OpenStreetMap / Nominatim : © contributeurs OpenStreetMap, licence ODbL.
- Positions relevées sur Google Maps : vérifiez les conditions d'utilisation de Google
  avant toute publication ou redistribution de ces coordonnées.
