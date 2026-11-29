
import pandas as pd
from pathlib import Path

# 1. Définir les chemins
BASE_DIR = Path(__file__).resolve().parents[1]

INPUT_FILE = BASE_DIR / "data" / "raw" / "Liste_hopitaux_2025.xlsx"
OUTPUT_FILE = BASE_DIR / "data" / "processed" / "hospitals_clean.csv"

# 2. Charger le fichier Excel
df = pd.read_excel(
    INPUT_FILE,
    sheet_name="Hopitaux_2025"
)

initial_count = len(df)

# 3. Renommer les colonnes
df = df.rename(columns={
    "Region": "region",
    "Province-Delegation": "province",
    "Commune": "commune",
    "Nom_Etablissement": "establishment_name",
    "Categorie": "category_code"
})

# 4. Nettoyer les colonnes textuelles
text_columns = [
    "region",
    "province",
    "commune",
    "establishment_name",
    "category_code"
]

for col in text_columns:
    df[col] = df[col].astype("string").str.strip()
    df[col] = df[col].str.replace(r"\s+", " ", regex=True)

# Uniformiser l'espacement avant les parenthèses
df["commune"] = df["commune"].str.replace(
    r"\s*\(", " (", regex=True
)

# 5. Ajouter les informations techniques
df.insert(0, "source_record_id", range(1, len(df) + 1))

df["data_year"] = 2025
df["source_file"] = "Liste_hopitaux_2025.xlsx"

# 6. Contrôles qualité
print("========== CONTROLE QUALITE ==========")

print("\nNombre initial :", initial_count)
print("Nombre après nettoyage :", len(df))

print("\nValeurs manquantes :")
print(df.isnull().sum())

print("\nCatégories présentes :")
print(df["category_code"].value_counts())

print("\nDoublons exacts :")
print(df.duplicated(subset=text_columns).sum())

# Vérifications
assert len(df) == initial_count
assert df[text_columns].notna().all().all()

# 7. Créer le dossier si nécessaire
OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

# 8. Exporter
df.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")

print("\nFichier nettoyé créé avec succès !")
print(OUTPUT_FILE)
