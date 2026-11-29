
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]

INPUT_FILE = BASE_DIR / "data" / "processed" / "hospitals_clean.csv"
OUTPUT_FILE = INPUT_FILE

# Dictionnaire des catégories hospitalières
category_mapping = {
    "HP": "Hôpital Provincial",
    "HPr": "Hôpital de Proximité",
    "HIR": "Hôpital Interrégional",
    "HR": "Hôpital Régional",
    "CPU": "Centre Psychiatrique Universitaire",
    "CRO": "Centre Régional d'Oncologie",
    "HPsyP": "Hôpital Psychiatrique Provincial",
    "HPsyR": "Hôpital Psychiatrique Régional"
}

# Charger les données nationales nettoyées
df = pd.read_csv(INPUT_FILE)

initial_count = len(df)

# Enrichir les catégories
df["category_name"] = df["category_code"].map(category_mapping)

# Vérifier les catégories non reconnues
unknown_codes = df.loc[
    df["category_name"].isna(),
    "category_code"
].unique()

print("Nombre initial :", initial_count)

print("\nRépartition des catégories :")
print(
    df.groupby(["category_code", "category_name"], dropna=False)
    .size()
    .reset_index(name="nombre")
    .to_string(index=False)
)

if len(unknown_codes) > 0:
    print("\nCodes non reconnus :", unknown_codes)
else:
    print("\nTous les codes ont été reconnus.")

# Vérifier qu'aucune ligne n'a été perdue
assert len(df) == initial_count

# Enregistrer le fichier enrichi
df.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")

print("\nFichier national enrichi :", OUTPUT_FILE)
print("Nombre final :", len(df))

