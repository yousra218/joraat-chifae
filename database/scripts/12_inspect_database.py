
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DB_FILE = BASE_DIR / "db" / "joraat_chifae.db"

connection = sqlite3.connect(DB_FILE)
cursor = connection.cursor()

tables = [
    "physical_locations",
    "health_establishments",
    "source_records"
]

for table in tables:
    print(f"\n========== {table.upper()} ==========")

    cursor.execute(f"PRAGMA table_info({table})")
    columns = cursor.fetchall()

    for column in columns:
        column_id, name, data_type, not_null, default, primary_key = column

        print(
            f"Colonne : {name} | "
            f"Type : {data_type} | "
            f"Clé primaire : {primary_key} | "
            f"Obligatoire : {not_null}"
        )
# Vérifier le nombre d'enregistrements dans chaque table
print("\n========== NOMBRE D'ENREGISTREMENTS ==========")

tables = [
    "physical_locations",
    "health_establishments",
    "source_records"
]

for table in tables:
    cursor.execute(f"SELECT COUNT(*) FROM {table}")
    count = cursor.fetchone()[0]
    print(f"{table} : {count} lignes")
connection.close()
