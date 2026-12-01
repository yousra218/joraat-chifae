#!/usr/bin/env python3
"""
20_seed_services.py
-------------------
Crée les tables des services, statuts, comptes staff, réclamations et avis,
puis remplit le catalogue des services et l'offre type par catégorie.

Principe (version prototype) :
  - chaque catégorie d'établissement (DR, CSR-1, CSU-2, HP...) offre une liste
    type de services (category_services) ;
  - quelques établissements particuliers ont des exceptions (ajout ou retrait
    d'un service) ;
  - la vue v_establishment_services donne l'offre réelle de chaque établissement,
    ce qui permet au patient de choisir un service et de trouver où aller.

Chaque lien catégorie → service indique son niveau de preuve :
  officiel  : décrit par un texte ou document officiel
  observe   : constaté dans des communiqués sur des établissements de cette catégorie
  hypothese : supposition raisonnable, à confirmer

Entrées : schema/schema.sql
          data/raw/services/services_catalogue.csv
          data/raw/services/category_services.csv
          data/raw/services/service_overrides.csv
Base    : db/joraat_chifae.db  (remplie par les scripts 14 et 19)

Le script peut être relancé : il met à jour le catalogue sans créer de doublons,
et ne touche jamais aux statuts, réclamations, avis ni comptes staff.
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)

# ==================================================
# 1. CONFIGURATION DES CHEMINS
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]
DB_FILE = BASE_DIR / "db" / "joraat_chifae.db"
SCHEMA_FILE = BASE_DIR / "schema" / "schema.sql"
SERVICES_DIR = BASE_DIR / "data" / "raw" / "services"
CATALOGUE_FILE = SERVICES_DIR / "services_catalogue.csv"
CATEGORY_FILE = SERVICES_DIR / "category_services.csv"
OVERRIDES_FILE = SERVICES_DIR / "service_overrides.csv"

# ==================================================
# 2. VERIFICATION DES FICHIERS
# ==================================================

for path in (DB_FILE, SCHEMA_FILE, CATALOGUE_FILE, CATEGORY_FILE, OVERRIDES_FILE):
    if not path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {path}")

catalogue = pd.read_csv(CATALOGUE_FILE, encoding="utf-8").fillna("")
category_services = pd.read_csv(CATEGORY_FILE, encoding="utf-8").fillna("")
overrides = pd.read_csv(OVERRIDES_FILE, encoding="utf-8").fillna("")

# ==================================================
# 2b. CONTROLE DES FICHIERS CSV (structure et contenu)
# ==================================================
# Le contenu des CSV peut évoluer (lignes ajoutées, retirées, corrigées),
# mais pas leur structure : mêmes colonnes, dans le même ordre, et des valeurs
# autorisées. Toute anomalie arrête le script avant de toucher à la base.

EXPECTED_COLUMNS = {
    CATALOGUE_FILE: ["service_code", "service_name", "domain", "description"],
    CATEGORY_FILE: ["category_code", "service_code", "evidence", "source"],
    OVERRIDES_FILE: ["establishment_name", "category_code", "service_code", "action", "note"],
}
ALLOWED = {"evidence": {"officiel", "observe", "hypothese"}, "action": {"add", "remove"}}

errors = []
for path, df in ((CATALOGUE_FILE, catalogue), (CATEGORY_FILE, category_services),
                 (OVERRIDES_FILE, overrides)):
    if list(df.columns) != EXPECTED_COLUMNS[path]:
        errors.append(f"{path.name} : colonnes {list(df.columns)}, "
                      f"attendues {EXPECTED_COLUMNS[path]}")
        continue
    for column, allowed in ALLOWED.items():
        if column in df.columns:
            bad = sorted(set(df[column]) - allowed)
            if bad:
                errors.append(f"{path.name} : valeurs interdites dans '{column}' : {bad}")
    required = [c for c in df.columns if c not in ("description", "note", "source")]
    empty = df[required].eq("").any(axis=1)
    for i in df.index[empty]:
        errors.append(f"{path.name} ligne {i + 2} : case obligatoire vide")

if not errors:
    if catalogue["service_code"].duplicated().any():
        errors.append("services_catalogue.csv : service_code en double : "
                      f"{sorted(catalogue.loc[catalogue['service_code'].duplicated(), 'service_code'])}")
    dup = category_services.duplicated(["category_code", "service_code"])
    for _, r in category_services[dup].iterrows():
        errors.append(f"category_services.csv : lien en double {r.category_code} → {r.service_code}")
    bad_codes = catalogue.loc[~catalogue["service_code"].str.fullmatch(r"[A-Z][A-Z0-9_]*"),
                              "service_code"]
    for code in bad_codes:
        errors.append(f"services_catalogue.csv : code '{code}' invalide "
                      "(majuscules, chiffres et _ uniquement)")
    unknown = set(category_services["service_code"]) - set(catalogue["service_code"])
    unknown |= set(overrides["service_code"]) - set(catalogue["service_code"])
    if unknown:
        errors.append(f"Services utilisés mais absents du catalogue : {sorted(unknown)}")

# Un service déjà présent dans la base ne doit pas disparaître ni être renommé :
# l'application, les statuts et les réclamations s'appuient sur son code.
with sqlite3.connect(DB_FILE) as check:
    has_table = check.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='services'").fetchone()
    known_codes = {r[0] for r in check.execute("SELECT service_code FROM services")} \
        if has_table else set()
removed = known_codes - set(catalogue["service_code"])
if removed:
    errors.append("service_code présents dans la base mais retirés du catalogue "
                  f"(renommage ou suppression interdits) : {sorted(removed)}")

if errors:
    print("\n========== FICHIERS CSV REFUSÉS ==========")
    for e in errors:
        print("  [ERREUR]", e)
    print("\nRien n'a été modifié dans la base. Corrigez les CSV puis relancez.")
    sys.exit(1)
print("[OK] Fichiers CSV conformes (colonnes, valeurs, codes)")

# ==================================================
# 3. CONNEXION A SQLITE
# ==================================================

connection = sqlite3.connect(DB_FILE)

try:
    cursor = connection.cursor()

    # 3.1 Créer les tables manquantes (CREATE TABLE IF NOT EXISTS : sans risque)
    connection.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
    cursor.execute("PRAGMA foreign_keys = ON")

    # 3.2 Catalogue des services
    for _, s in catalogue.iterrows():
        cursor.execute("""
            INSERT INTO services (service_code, service_name, domain, description)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(service_code) DO UPDATE SET
                service_name = excluded.service_name,
                domain = excluded.domain,
                description = excluded.description
        """, (s.service_code, s.service_name, s.domain, s.description or None))

    # 3.3 Offre type par catégorie : remplacée en entier par le contenu du CSV
    cursor.execute("DELETE FROM category_services")
    cursor.executemany("""
        INSERT INTO category_services (category_code, service_code, evidence, source)
        VALUES (?, ?, ?, ?)
    """, category_services[["category_code", "service_code", "evidence", "source"]]
        .itertuples(index=False, name=None))

    # 3.4 Exceptions par établissement
    cursor.execute("DELETE FROM establishment_service_overrides")
    applied, problems = 0, []
    for _, o in overrides.iterrows():
        matches = cursor.execute("""
            SELECT establishment_id FROM health_establishments
            WHERE establishment_name = ? AND category_code = ?
        """, (o.establishment_name, o.category_code)).fetchall()
        if len(matches) != 1:
            problems.append(f"{o.establishment_name} ({o.category_code}) : "
                            f"{len(matches)} établissement(s) trouvé(s)")
            continue
        cursor.execute("""
            INSERT INTO establishment_service_overrides
                (establishment_id, service_code, action, note)
            VALUES (?, ?, ?, ?)
        """, (matches[0][0], o.service_code, o.action, o.note or None))
        applied += 1

    connection.commit()

    # ==================================================
    # 4. BILAN ET CONTROLES
    # ==================================================

    n_services = cursor.execute("SELECT COUNT(*) FROM services").fetchone()[0]
    categories_db = {r[0] for r in cursor.execute(
        "SELECT DISTINCT category_code FROM health_establishments")}
    categories_mapped = set(category_services["category_code"])
    without_offer = cursor.execute("""
        SELECT he.category_code, COUNT(*)
        FROM health_establishments he
        WHERE NOT EXISTS (SELECT 1 FROM v_establishment_services v
                          WHERE v.establishment_id = he.establishment_id)
        GROUP BY he.category_code
    """).fetchall()

    print("\n========== BILAN DU CATALOGUE DES SERVICES ==========")
    print("Services au catalogue              :", n_services)
    print("Liens catégorie → service          :", len(category_services))
    print("  dont par niveau de preuve        :",
          category_services["evidence"].value_counts().to_dict())
    print("Exceptions appliquées              :", applied, "/", len(overrides))
    for p in problems:
        print("    [WARN]", p)
    print("Catégories de la base sans offre   :", sorted(categories_db - categories_mapped))
    print("Établissements sans aucun service  :", dict(without_offer))

    print("\n========== NOMBRE D'ÉTABLISSEMENTS PAR SERVICE ==========")
    per_service = pd.read_sql_query("""
        SELECT s.service_name AS service, COUNT(DISTINCT v.establishment_id) AS etablissements
        FROM services s
        LEFT JOIN v_establishment_services v ON v.service_code = s.service_code
        GROUP BY s.service_code
        ORDER BY etablissements DESC
    """, connection)
    print(per_service.to_string(index=False))

    print("\n========== EXEMPLE : OÙ ACCOUCHER À LARACHE ? ==========")
    example = pd.read_sql_query("""
        SELECT he.establishment_name AS etablissement, he.category_code AS categorie,
               pl.commune, pl.geo_confidence AS position
        FROM v_establishment_services v
        JOIN health_establishments he ON he.establishment_id = v.establishment_id
        LEFT JOIN physical_locations pl ON pl.location_id = he.location_id
        WHERE v.service_code = 'ACCOUCHEMENT' AND pl.province = 'Larache'
        ORDER BY he.category_code
    """, connection)
    print(example.to_string(index=False) if len(example) else "(aucun : lancez d'abord le script 19)")

    if problems:
        sys.exit(1)
    print("\nCatalogue des services importé avec succès !")

except Exception as error:
    connection.rollback()
    print("\nErreur lors de l'import du catalogue :")
    print(error)
    raise

finally:
    connection.close()
