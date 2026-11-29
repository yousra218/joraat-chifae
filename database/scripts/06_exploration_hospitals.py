
import pandas as pd
from pathlib import Path

# Chemin du projet
BASE_DIR = Path(__file__).resolve().parents[1]

# Chemin du fichier Excel
FILE_PATH = BASE_DIR / "data" / "raw" / "Liste_hopitaux_2025.xlsx"

# Lire toutes les feuilles du fichier
excel = pd.ExcelFile(FILE_PATH)

print("========== FEUILLES DISPONIBLES ==========")
print(excel.sheet_names)

# Explorer chaque feuille
for sheet in excel.sheet_names:

    print(f"\n========== FEUILLE : {sheet} ==========")

    df = pd.read_excel(FILE_PATH, sheet_name=sheet)

    print("\nDimensions :", df.shape)

    print("\nColonnes :")
    print(df.columns.tolist())

    print("\nPremières lignes :")
    print(df.head(10).to_string())

    print("\nTypes des colonnes :")
    print(df.dtypes)

    print("\nValeurs manquantes :")
    print(df.isnull().sum())

    print("\nNombre de doublons exacts :")
    print(df.duplicated().sum())
