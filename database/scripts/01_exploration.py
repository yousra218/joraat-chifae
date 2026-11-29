
import pandas as pd
from pathlib import Path

# Chemin du fichier
BASE_DIR = Path(__file__).resolve().parents[1]
FILE_PATH = BASE_DIR / "data" / "raw" / "ESSP_2025.xlsx"

# Vérification
if not FILE_PATH.exists():
    raise FileNotFoundError(f"Fichier introuvable : {FILE_PATH}")

# Lecture du fichier Excel
excel = pd.ExcelFile(FILE_PATH)

print("FEUILLES DISPONIBLES :")
print(excel.sheet_names)

# Exploration de chaque feuille
for sheet in excel.sheet_names:

    print("\n" + "=" * 70)
    print(f"FEUILLE : {sheet}")
    print("=" * 70)

    df = pd.read_excel(FILE_PATH, sheet_name=sheet)

    print("\nDimensions :", df.shape)

    print("\nNoms des colonnes :")
    print(df.columns.tolist())

    print("\nAperçu des 10 premières lignes :")
    print(df.head(10).to_string())

    print("\nTypes des colonnes :")
    print(df.dtypes)

    print("\nValeurs manquantes :")
    print(df.isna().sum())

    print("\nNombre de lignes dupliquées :")
    print(df.duplicated().sum())

