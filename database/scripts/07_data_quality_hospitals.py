
import pandas as pd
from pathlib import Path

# Chemin du projet
BASE_DIR = Path(__file__).resolve().parents[1]

FILE_PATH = BASE_DIR / "data" / "raw" / "Liste_hopitaux_2025.xlsx"

# Charger le fichier
df = pd.read_excel(FILE_PATH, sheet_name="Hopitaux_2025")

print("========== CONTROLE QUALITE HOPITAUX ==========")

# 1. Répartition par région
print("\nRépartition par région :")
print(df["Region"].value_counts())

# 2. Répartition par province
print("\nRépartition par province/délégation :")
print(df["Province-Delegation"].value_counts())

# 3. Répartition par catégorie
print("\nRépartition par catégorie :")
print(df["Categorie"].value_counts())

# 4. Nombre de noms d'établissements uniques
print("\nNombre de noms uniques :")
print(df["Nom_Etablissement"].nunique())

# 5. Noms d'établissements répétés
print("\nNoms répétés :")
repeated_names = df[
    df.duplicated(subset=["Nom_Etablissement"], keep=False)
].sort_values("Nom_Etablissement")

print(repeated_names.to_string(index=False))

# 6. Espaces au début ou à la fin
print("\nEspaces superflus :")

for col in df.select_dtypes(include=["object", "str"]).columns:
    count = df[col].ne(df[col].str.strip()).sum()
    print(f"{col} : {count}")

# 7. Valeurs uniques des catégories
print("\nCodes catégories présents :")
print(sorted(df["Categorie"].dropna().unique()))

# 8. Doublons sur toutes les colonnes
print("\nDoublons exacts :", df.duplicated().sum())
