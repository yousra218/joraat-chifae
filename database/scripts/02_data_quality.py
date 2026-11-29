
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
FILE_PATH = BASE_DIR / "data" / "raw" / "ESSP_2025.xlsx"

df = pd.read_excel(FILE_PATH, sheet_name="RESSP 2025")

# 1. Vérifier les valeurs uniques par colonne
print("\n========== VALEURS UNIQUES ==========")

for col in df.columns:
    print(f"\n{col} : {df[col].nunique()} valeurs uniques")
    print(df[col].value_counts().head(15).to_string())

# 2. Vérifier les catégories
print("\n========== CATEGORIES ==========")
print(df["Categorie"].value_counts().to_string())

# 3. Vérifier les régions
print("\n========== REGIONS ==========")
print(df["Region"].value_counts().to_string())

# 4. Vérifier les provinces
print("\n========== PROVINCES ==========")
print(df["Province_Delegation"].value_counts().to_string())

# 5. Vérifier les communes
print("\n========== COMMUNES ==========")
print(df["Commune"].value_counts().head(30).to_string())

# 6. Détecter les espaces au début ou à la fin
print("\n========== ESPACES INUTILES ==========")

for col in df.select_dtypes(include="str").columns:
    mask = df[col].ne(df[col].str.strip())
    print(f"{col} : {mask.sum()} valeurs avec espaces")

# 7. Vérifier les noms répétés avec plusieurs catégories
print("\n========== NOMS AVEC PLUSIEURS CATEGORIES ==========")

grouped = df.groupby(
    ["Region", "Province_Delegation", "Commune", "Nom_Etablissement"]
)["Categorie"].nunique()

print(grouped[grouped > 1].sort_values(ascending=False).head(30))

# 8. Détecter les noms de communes suspects
print("\n========== COMMUNES SUSPECTES ==========")

for value in sorted(df["Commune"].unique()):
    if "Hoceima" in value or "Hoc" in value:
        print(repr(value))
