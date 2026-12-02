"""
Connexion à la base SQLite du projet.

Le backend ne lit jamais la base directement : il passe toujours par get_connection().
Si un jour on passe à PostgreSQL, c'est le seul fichier à changer.
"""
import sqlite3
from pathlib import Path

# backend/app/database/connection.py -> remonter de 3 dossiers -> racine du projet
DB_FILE = Path(__file__).resolve().parents[3] / "database" / "db" / "joraat_chifae.db"


def get_connection() -> sqlite3.Connection:
    """Ouvre une connexion à la base. Chaque ligne lue se comporte comme un dictionnaire."""
    if not DB_FILE.exists():
        raise FileNotFoundError(
            f"Base introuvable : {DB_FILE}. Lancez d'abord : python database/build_database.py"
        )
    connection = sqlite3.connect(DB_FILE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection