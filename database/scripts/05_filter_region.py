
import pandas as pd
from pathlib import Path

# Chemins des fichiers
BASE_DIR = Path(__file__).resolve().parents[1]

INPUT_FILE = BASE_DIR / "data" / "processed" / "health_establishments_clean.csv"
OUTPUT_FILE = BASE_DIR / "data" / "processed" / "health_establishments_tta.csv"

# Charger le fichier national nettoyé
df = pd.read_csv(INPUT_FILE)

# Filtrer la région Tanger-Tétouan-Al Hoceïma
target_region = "Tanger-Tetouan-Al Hoceima"

df_tta = df[
    df["region"].str.strip() == target_region
].copy()

# Contrôles
print("========== FILTRAGE REGIONAL ==========")
print("Nombre initial :", len(df))
print("Nombre après filtrage :", len(df_tta))

print("\nRépartition par province/délégation :")
print(df_tta["province"].value_counts())

print("\nRépartition par catégorie :")
print(df_tta["category_code"].value_counts())

print("\nRégions présentes :")
print(df_tta["region"].unique())

# Vérification
assert len(df_tta) > 0
assert df_tta["region"].nunique() == 1
assert df_tta["region"].iloc[0] == target_region

# Export
df_tta.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")

print("\nFichier régional créé :", OUTPUT_FILE)
