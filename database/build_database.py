"""
Reconstruit la base joraat_chifae.db à partir des CSV et des scripts.

Usage (depuis la racine du projet) :
    python database/build_database.py              base complète, avec données de test
    python database/build_database.py --sans-test  base sans les données de test (script 21)

L'ancienne base est d'abord copiée dans db/joraat_chifae_sauvegarde.db (ignorée par Git),
puis supprimée : la nouvelle base repart de zéro.
"""
import shutil
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = BASE_DIR / "scripts"
DB_FILE = BASE_DIR / "db" / "joraat_chifae.db"
BACKUP_FILE = BASE_DIR / "db" / "joraat_chifae_sauvegarde.db"

# Ordre d'exécution : chaque script a besoin de ce que les précédents ont créé
STEPS = [
    ("11_create_database.py", "Création des tables"),
    ("14_import_data.py", "Import des établissements"),
    ("19_import_geolocations.py", "Import des positions GPS"),
    ("20_seed_services.py", "Catalogue des services"),
    ("21_seed_test_data.py", "Données de test"),
    ("22_seed_opening_hours.py", "Horaires d'ouverture"),
    ("15_verify_import.py", "Vérification finale"),
]


def main() -> int:
    skip_test_data = "--sans-test" in sys.argv
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)

    # 1. Sauvegarder puis supprimer l'ancienne base
    if DB_FILE.exists():
        shutil.copy2(DB_FILE, BACKUP_FILE)
        DB_FILE.unlink()
        print(f"[INFO] Ancienne base sauvegardée dans {BACKUP_FILE.name}, puis supprimée")

    # 2. Lancer les scripts un par un
    for number, (script, label) in enumerate(STEPS, start=1):
        if skip_test_data and script.startswith("21_"):
            print(f"\n[{number}/{len(STEPS)}] {label} : ignoré (--sans-test)")
            continue

        print(f"\n{'=' * 60}\n[{number}/{len(STEPS)}] {label} ({script})\n{'=' * 60}")
        result = subprocess.run([sys.executable, str(SCRIPTS_DIR / script)])

        if result.returncode != 0:
            print(f"\n[ERREUR] Le script {script} a échoué : construction arrêtée.")
            print(f"[INFO] Votre ancienne base est intacte dans {BACKUP_FILE.name}")
            return 1

    print(f"\n{'=' * 60}\nBase reconstruite avec succès : {DB_FILE}\n{'=' * 60}")
    return 0


if __name__ == "__main__":
    sys.exit(main())