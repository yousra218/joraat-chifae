
import pandas as pd
from pathlib import Path

# Chemins
BASE_DIR = Path(__file__).resolve().parents[1]

INPUT_FILE = BASE_DIR / "data" / "processed" / "hospitals_clean.csv"
OUTPUT_FILE = BASE_DIR / "data" / "processed" / "hospitals_tta.csv"

# Charger les données nettoyées
df = pd.read_csv(INPUT_FILE)

# Filtrer Tanger-Tétouan-Al Hoceïma
target_region = "Tanger-Tetouan-Al Hoceima"

df_tta = df[
    df["region"].str.strip() == target_region
].copy()

# Contrôles
print("========== FILTRAGE REGIONAL HOPITAUX ==========")

print("\nNombre initial :", len(df))
print("Nombre après filtrage :", len(df_tta))

print("\nRépartition par province/délégation :")
print(df_tta["province"].value_counts())

print("\nRépartition par catégorie :")
print(df_tta["category_code"].value_counts())

print("\nRégions présentes :")
print(df_tta["region"].unique())

# Vérifications
assert len(df_tta) == 24
assert df_tta["region"].nunique() == 1
assert df_tta["region"].iloc[0] == target_region

# Export
df_tta.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")

print("\nFichier régional créé avec succès !")
print(OUTPUT_FILE)
