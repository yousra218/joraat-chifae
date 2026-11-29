
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data" / "processed"

files = ["essp_tta.csv", "hospitals_tta.csv"]

for filename in files:
    file_path = DATA_DIR / filename
    df = pd.read_csv(file_path)

    print(f"\n========== {filename} ==========")
    print("Nombre de lignes :", len(df))
    print("Colonnes :", df.columns.tolist())
    print("category_name manquants :", df["category_name"].isna().sum())
    print("source_record_id manquants :", df["source_record_id"].isna().sum())

print("\nVérification terminée.")
