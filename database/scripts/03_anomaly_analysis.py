
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
FILE_PATH = BASE_DIR / "data" / "raw" / "ESSP_2025.xlsx"

df = pd.read_excel(FILE_PATH, sheet_name="RESSP 2025")

# A. Examiner les 64 noms contenant des espaces inutiles
print("\n========== ESPACES DANS LES NOMS ==========")

mask = df["Nom_Etablissement"].ne(
    df["Nom_Etablissement"].str.strip()
)

print("Nombre de valeurs concernées :", mask.sum())

print(
    df.loc[mask, [
        "Region",
        "Province_Delegation",
        "Commune",
        "Nom_Etablissement",
        "Categorie"
    ]].to_string(index=False)
)

# B. Examiner les noms ayant plusieurs catégories
print("\n========== NOMS AVEC PLUSIEURS CATEGORIES ==========")

group_cols = [
    "Region",
    "Province_Delegation",
    "Commune",
    "Nom_Etablissement"
]

grouped = df.groupby(group_cols)["Categorie"].agg(
    lambda x: sorted(set(x))
)

multiple = grouped[grouped.apply(len) > 1]

print("Nombre de groupes concernés :", len(multiple))
print(multiple.to_string())

# C. Examiner les enregistrements ayant le même nom
# dans une même commune, mais plusieurs fois
print("\n========== NOMS REPETES DANS UNE COMMUNE ==========")

duplicates = df[
    df.duplicated(
        subset=["Province_Delegation", "Commune", "Nom_Etablissement"],
        keep=False
    )
].sort_values(
    ["Province_Delegation", "Commune", "Nom_Etablissement"]
)

print("Nombre de lignes concernées :", len(duplicates))

print(
    duplicates.head(100).to_string(index=False)
)

# D. Vérifier les valeurs textuelles vides
print("\n========== CHAINES VIDES ==========")

for col in df.columns:
    empty = df[col].str.strip().eq("").sum()
    print(f"{col} : {empty} chaînes vides")
