
import pandas as pd
import re
from pathlib import Path

# ==========================================
# 1. CHEMINS
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[1]

INPUT_FILE = BASE_DIR / "data" / "raw" / "ESSP_2025.xlsx"
OUTPUT_DIR = BASE_DIR / "data" / "processed"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = OUTPUT_DIR / "health_establishments_clean.csv"

# ==========================================
# 2. CHARGEMENT
# ==========================================

df = pd.read_excel(INPUT_FILE, sheet_name="RESSP 2025")

initial_rows = len(df)

print("Nombre initial de lignes :", initial_rows)

# ==========================================
# 3. NETTOYAGE DES COLONNES
# ==========================================

# Uniformiser les noms des colonnes
df.columns = (
    df.columns
    .str.strip()
    .str.lower()
)

# Renommer pour avoir des noms cohérents
df = df.rename(columns={
    "region": "region",
    "province_delegation": "province",
    "commune": "commune",
    "nom_etablissement": "establishment_name",
    "categorie": "category_code"
})

# ==========================================
# 4. NETTOYAGE DES VALEURS TEXTUELLES
# ==========================================

text_columns = [
    "region",
    "province",
    "commune",
    "establishment_name",
    "category_code"
]

for col in text_columns:

    # Convertir en chaîne et retirer les espaces
    df[col] = df[col].astype("string").str.strip()

    # Remplacer plusieurs espaces par un seul
    df[col] = df[col].str.replace(
        r"\s+",
        " ",
        regex=True
    )

# Harmoniser les espaces avant les parenthèses
df["commune"] = df["commune"].str.replace(
    r"\s*\(",
    " (",
    regex=True
)

# Uniformiser les codes de catégorie
df["category_code"] = df["category_code"].str.upper()

# ==========================================
# 5. DICTIONNAIRE DES CATEGORIES
# ==========================================

category_mapping = {
    "CSR-1": "Centre de Santé Rural niveau 1",
    "CSR-2": "Centre de Santé Rural niveau 2",
    "CSU-1": "Centre de Santé Urbain niveau 1",
    "CSU-2": "Centre de Santé Urbain niveau 2",
    "DR": "Dispensaire Rural",
    "LSP": "Laboratoire de Santé Publique",
    "CRSR": "Centre de Référence en Santé de Reproduction",
    "CDTMR": "Centre de Diagnostic et de Traitement des Maladies Respiratoires"
}

df["category_name"] = df["category_code"].map(category_mapping)

# ==========================================
# 6. AJOUT DES INFORMATIONS DE TRAÇABILITE
# ==========================================

# Identifiant technique de l'enregistrement source
df.insert(
    0,
    "source_record_id",
    range(1, len(df) + 1)
)

df["data_year"] = 2025
df["source_file"] = "ESSP_2025.xlsx"

# ==========================================
# 7. CONTROLES QUALITE
# ==========================================

print("\n========== CONTROLE QUALITE ==========")

print("Lignes initiales :", initial_rows)
print("Lignes après nettoyage :", len(df))

print("\nValeurs manquantes :")
print(df.isna().sum())

print("\nCatégories non reconnues :")
print(
    df.loc[
        df["category_name"].isna(),
        "category_code"
    ].unique()
)

print("\nNombre d'enregistrements par catégorie :")
print(df["category_code"].value_counts())

print("\nDoublons exacts après nettoyage :")
print(df.duplicated(
    subset=text_columns
).sum())

# Vérifier que les lignes n'ont pas été supprimées
assert len(df) == initial_rows

# Vérifier que toutes les catégories sont reconnues
assert df["category_name"].notna().all()

# ==========================================
# 8. EXPORTATION
# ==========================================

df.to_csv(
    OUTPUT_FILE,
    index=False,
    encoding="utf-8-sig"
)

print("\nFichier nettoyé créé avec succès !")
print(OUTPUT_FILE)
