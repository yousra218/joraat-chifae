
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DB_FILE = BASE_DIR / "db" / "joraat_chifae.db"

connection = sqlite3.connect(DB_FILE)
cursor = connection.cursor()

try:
    print("========== REPARTITION DES ETABLISSEMENTS ==========")

    cursor.execute("""
        SELECT source_type, COUNT(*)
        FROM health_establishments
        GROUP BY source_type
    """)

    for source_type, count in cursor.fetchall():
        print(f"{source_type} : {count}")

    print("\n========== CATEGORIES MANQUANTES ==========")

    cursor.execute("""
        SELECT COUNT(*)
        FROM health_establishments
        WHERE category_code IS NULL
           OR category_name IS NULL
    """)

    print("Categories manquantes :", cursor.fetchone()[0])

    print("\n========== VERIFICATION DES RELATIONS ==========")

    cursor.execute("""
        SELECT COUNT(*)
        FROM source_records sr
        LEFT JOIN health_establishments he
        ON sr.establishment_id = he.establishment_id
        WHERE he.establishment_id IS NULL
    """)

    print("Sources sans établissement :", cursor.fetchone()[0])

    print("\n========== DOUBLONS DES SOURCES ==========")

    cursor.execute("""
        SELECT COUNT(*)
        FROM (
            SELECT source_file, original_record_id
            FROM source_records
            GROUP BY source_file, original_record_id
            HAVING COUNT(*) > 1
        )
    """)

    print("References sources en double :", cursor.fetchone()[0])

    print("\n========== INTEGRITE SQLITE ==========")

    cursor.execute("PRAGMA foreign_key_check")
    errors = cursor.fetchall()

    print("Erreurs de clés étrangères :", len(errors))

finally:
    connection.close()
