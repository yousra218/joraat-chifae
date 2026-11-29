
import sqlite3
from pathlib import Path

# Chemin principal du dossier database
BASE_DIR = Path(__file__).resolve().parents[1]

# Chemins du schéma SQL et de la base SQLite
SCHEMA_FILE = BASE_DIR / "schema" / "schema.sql"
DB_FILE = BASE_DIR / "db" / "joraat_chifae.db"

# Vérifier que le schéma existe
if not SCHEMA_FILE.exists():
    raise FileNotFoundError(f"Schéma introuvable : {SCHEMA_FILE}")

# Créer la connexion à SQLite
connection = sqlite3.connect(DB_FILE)

try:
    # Activer les clés étrangères
    connection.execute("PRAGMA foreign_keys = ON;")

    # Lire et exécuter le schéma SQL
    with open(SCHEMA_FILE, "r", encoding="utf-8") as file:
        schema = file.read()

    connection.executescript(schema)

    # Vérifier les colonnes de health_establishments
    cursor = connection.cursor()
    cursor.execute("PRAGMA table_info(health_establishments)")
    columns = [column[1] for column in cursor.fetchall()]

    # Ajouter category_name si elle n'existe pas
    if "category_name" not in columns:
        cursor.execute("""
            ALTER TABLE health_establishments
            ADD COLUMN category_name TEXT
        """)
        print("Colonne category_name ajoutée avec succès.")
    else:
        print("Colonne category_name déjà présente.")

    connection.commit()

    print("\nBase de données créée / mise à jour avec succès !")
    print(f"Emplacement : {DB_FILE}")

    # Vérifier les tables
    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name NOT LIKE 'sqlite_%';
    """)

    tables = cursor.fetchall()

    print("\nTables présentes :")
    for table in tables:
        print("-", table[0])

    # Afficher les colonnes de health_establishments
    cursor.execute("PRAGMA table_info(health_establishments)")

    print("\nColonnes de health_establishments :")
    for column in cursor.fetchall():
        print("-", column[1])

finally:
    connection.close()
