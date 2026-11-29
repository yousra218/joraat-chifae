
import sqlite3
import pandas as pd
from pathlib import Path

# ==================================================
# 1. CONFIGURATION DES CHEMINS
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]

DATA_DIR = BASE_DIR / "data" / "processed"
DB_FILE = BASE_DIR / "db" / "joraat_chifae.db"

FILES = {
    "ESSP": DATA_DIR / "essp_tta.csv",
    "HOSPITAL": DATA_DIR / "hospitals_tta.csv"
}

# ==================================================
# 2. VERIFICATION DES FICHIERS
# ==================================================

for source_type, file_path in FILES.items():
    if not file_path.exists():
        raise FileNotFoundError(
            f"Fichier introuvable : {file_path}"
        )

# ==================================================
# 3. CONNEXION A SQLITE
# ==================================================

connection = sqlite3.connect(DB_FILE)

try:
    cursor = connection.cursor()

    # Activer les clés étrangères
    cursor.execute("PRAGMA foreign_keys = ON")

    # ==================================================
    # 4. IMPORTATION DES DONNEES
    # ==================================================

    total_inserted = 0
    total_skipped = 0

    for source_type, file_path in FILES.items():

        print(f"\n========== IMPORTATION {source_type} ==========")

        df = pd.read_csv(file_path)

        inserted = 0
        skipped = 0

        for _, row in df.iterrows():

            original_id = str(row["source_record_id"])
            source_file = str(row["source_file"])

            # Vérifier si cet enregistrement existe déjà
            cursor.execute("""
                SELECT source_record_id
                FROM source_records
                WHERE original_record_id = ?
                AND source_file = ?
            """, (original_id, source_file))

            existing_record = cursor.fetchone()

            if existing_record:
                skipped += 1
                continue

            # Insérer l'établissement
            cursor.execute("""
                INSERT INTO health_establishments (
                    location_id,
                    establishment_name,
                    category_code,
                    category_name,
                    source_type,
                    data_year
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                None,
                str(row["establishment_name"]),
                str(row["category_code"]),
                str(row["category_name"]),
                source_type,
                int(row["data_year"])
            ))

            establishment_id = cursor.lastrowid

            # Insérer la provenance de l'établissement
            cursor.execute("""
                INSERT INTO source_records (
                    establishment_id,
                    original_record_id,
                    source_file
                )
                VALUES (?, ?, ?)
            """, (
                establishment_id,
                original_id,
                source_file
            ))

            inserted += 1

        total_inserted += inserted
        total_skipped += skipped

        print("Lignes du fichier :", len(df))
        print("Etablissements inseres :", inserted)
        print("Enregistrements deja existants :", skipped)

    # ==================================================
    # 5. VALIDATION DE LA TRANSACTION
    # ==================================================

    connection.commit()

    print("\n========== BILAN DE L'IMPORTATION ==========")
    print("Total insere :", total_inserted)
    print("Total ignore :", total_skipped)
    print("Importation terminee avec succes !")

except Exception as error:

    # Annuler toutes les insertions en cas d'erreur
    connection.rollback()

    print("\nErreur lors de l'importation :")
    print(error)

    raise

finally:
    connection.close()
