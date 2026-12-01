#!/usr/bin/env python3
"""
19_import_geolocations.py
-------------------------
Importe les positions calculées par le géocodage (scripts 16 à 18) dans la
base joraat_chifae.db.

Ce que fait le script :
  1. Ajoute à la table physical_locations les colonnes qui décrivent la
     fiabilité d'une position, si elles n'existent pas encore :
       geo_confidence  : haute, moyenne, faible, tres_faible
       geo_precision   : etablissement, localite, commune, province
       geo_source      : osm, google_maps, nominatim, centroide_commune, manuel, staff...
       geo_verified_by : compte staff qui a confirmé la position (portail Staff)
       geo_verified_at : date de cette confirmation
  2. Crée un emplacement physique par bâtiment. Les établissements qui
     partagent un bâtiment (même nom, même commune, ex. CSU-2 + CRSR + CDTMR
     "Bir Anzarane") partagent le même location_id.
  3. Relie chaque établissement à son emplacement (health_establishments.location_id).

Le script peut être relancé sans créer de doublons : un emplacement déjà
relié est mis à jour, pas recréé. Une position confirmée par le staff
(geo_source = 'staff') n'est jamais écrasée par le géocodage automatique.

Entrées : data/processed/essp_tta_geocoded.csv
          data/processed/hospitals_tta_geocoded.csv
          db/joraat_chifae.db  (remplie par le script 14)
"""
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

# ==================================================
# 1. CONFIGURATION DES CHEMINS
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data" / "processed"
DB_FILE = BASE_DIR / "db" / "joraat_chifae.db"

FILES = [
    DATA_DIR / "essp_tta_geocoded.csv",
    DATA_DIR / "hospitals_tta_geocoded.csv",
]

NEW_COLUMNS = {
    "geo_confidence": "TEXT",
    "geo_precision": "TEXT",
    "geo_source": "TEXT",
    "geo_verified_by": "TEXT",
    "geo_verified_at": "TEXT",
}

PROTECTED_SOURCES = {"staff"}   # positions confirmées par un établissement


def clean(value):
    """Convertit les valeurs vides de pandas (NaN) en None pour SQLite."""
    return None if pd.isna(value) else value


def building_key(row) -> tuple:
    """Même fichier source + province + commune + nom = même bâtiment.

    Le fichier source sépare les hôpitaux des ESSP : l'hôpital de proximité
    "Imzouren" et le centre de santé "Imzouren" sont deux bâtiments différents.
    """
    return (row["source_file"], row["province"], row["commune"],
            " ".join(str(row["establishment_name"]).casefold().split()))


# ==================================================
# 2. VERIFICATION DES FICHIERS
# ==================================================

for path in FILES + [DB_FILE]:
    if not path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {path}")

df = pd.concat([pd.read_csv(p, encoding="utf-8") for p in FILES], ignore_index=True)

# ==================================================
# 3. CONNEXION A SQLITE
# ==================================================

connection = sqlite3.connect(DB_FILE)

try:
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")

    # ----------------------------------------------
    # 3.1 Ajouter les colonnes de fiabilité si besoin
    # ----------------------------------------------
    existing = {r[1] for r in cursor.execute("PRAGMA table_info(physical_locations)")}
    for column, sql_type in NEW_COLUMNS.items():
        if column not in existing:
            cursor.execute(f"ALTER TABLE physical_locations ADD COLUMN {column} {sql_type}")
            print(f"[SCHEMA] Colonne ajoutée : physical_locations.{column}")

    # ----------------------------------------------
    # 3.2 Retrouver l'établissement de chaque ligne CSV
    # ----------------------------------------------
    lookup = {
        (str(original_id), source_file): (establishment_id, location_id)
        for original_id, source_file, establishment_id, location_id in cursor.execute("""
            SELECT sr.original_record_id, sr.source_file,
                   he.establishment_id, he.location_id
            FROM source_records sr
            JOIN health_establishments he ON he.establishment_id = sr.establishment_id
        """)
    }

    buildings = defaultdict(list)   # clé bâtiment -> lignes du CSV
    not_found = []
    for _, row in df.iterrows():
        key = (str(row["source_record_id"]), str(row["source_file"]))
        if key not in lookup:
            not_found.append(key)
            continue
        buildings[building_key(row)].append((row, *lookup[key]))

    # ----------------------------------------------
    # 3.3 Créer ou mettre à jour les emplacements
    # ----------------------------------------------
    created = updated = protected = linked = 0
    for members in buildings.values():
        row = members[0][0]                     # même position pour tout le bâtiment
        location_ids = {loc for _, _, loc in members if loc is not None}
        location_id = min(location_ids) if location_ids else None

        values = (
            row["province"], row["commune"],
            clean(row["latitude"]), clean(row["longitude"]),
            clean(row["geo_confidence"]), clean(row["geo_precision"]),
            clean(row["geo_source"]),
        )

        if location_id is None:
            cursor.execute("""
                INSERT INTO physical_locations (
                    province, commune, latitude, longitude,
                    geo_confidence, geo_precision, geo_source
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, values)
            location_id = cursor.lastrowid
            created += 1
        else:
            current_source = cursor.execute(
                "SELECT geo_source FROM physical_locations WHERE location_id = ?",
                (location_id,)).fetchone()[0]
            if current_source in PROTECTED_SOURCES:
                protected += 1
            else:
                cursor.execute("""
                    UPDATE physical_locations
                    SET province = ?, commune = ?, latitude = ?, longitude = ?,
                        geo_confidence = ?, geo_precision = ?, geo_source = ?
                    WHERE location_id = ?
                """, values + (location_id,))
                updated += 1

        for _, establishment_id, current_location in members:
            if current_location != location_id:
                cursor.execute(
                    "UPDATE health_establishments SET location_id = ? WHERE establishment_id = ?",
                    (location_id, establishment_id))
                linked += 1

    connection.commit()

    # ==================================================
    # 4. BILAN ET CONTROLES
    # ==================================================

    total = cursor.execute("SELECT COUNT(*) FROM health_establishments").fetchone()[0]
    without = cursor.execute(
        "SELECT COUNT(*) FROM health_establishments WHERE location_id IS NULL").fetchone()[0]
    shared = cursor.execute("""
        SELECT COUNT(*) FROM (
            SELECT location_id FROM health_establishments
            WHERE location_id IS NOT NULL
            GROUP BY location_id HAVING COUNT(*) > 1)
    """).fetchone()[0]
    confidence = Counter(dict(cursor.execute("""
        SELECT pl.geo_confidence, COUNT(*)
        FROM health_establishments he
        JOIN physical_locations pl ON pl.location_id = he.location_id
        GROUP BY pl.geo_confidence
    """).fetchall()))

    print("\n========== BILAN DE L'IMPORTATION DES POSITIONS ==========")
    print("Lignes géocodées lues          :", len(df))
    print("Emplacements créés             :", created)
    print("Emplacements mis à jour        :", updated)
    print("Emplacements staff conservés   :", protected)
    print("Liens établissement modifiés   :", linked)
    print("Bâtiments partagés (>1 étab.)  :", shared)
    print("Lignes CSV absentes de la base :", len(not_found))
    for key in not_found[:10]:
        print("    - record", key[0], "de", key[1])
    print(f"Établissements sans position   : {without} / {total}")
    print("Répartition par confiance      :",
          {k: confidence.get(k, 0) for k in ("haute", "moyenne", "faible", "tres_faible")})

    if without or not_found:
        print("\n[WARN] Certains établissements ne sont pas reliés : lancez d'abord le script 14.")
        sys.exit(1)
    print("\nImportation des positions terminée avec succès !")

except Exception as error:
    connection.rollback()
    print("\nErreur lors de l'importation des positions :")
    print(error)
    raise

finally:
    connection.close()