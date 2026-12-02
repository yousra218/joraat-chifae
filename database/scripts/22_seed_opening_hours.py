#!/usr/bin/env python3
"""
22_seed_opening_hours.py
------------------------
Charge les horaires d'ouverture dans la base (décision D10 : l'application ne doit
pas orienter un patient vers un établissement fermé sans le signaler).

Le modèle :
  - category_hours         : horaires habituels de chaque catégorie, pour les
                             services de jour (consultations, vaccination...)
  - category_services_24h  : services assurés 24h/24 (urgences, accouchement...),
                             seulement là où l'établissement offre ce service
  - establishment_hours    : horaires propres à un établissement (remplacent ceux
                             de sa catégorie)
  - special_hours_periods  : périodes à horaires spéciaux (ex. Ramadan)

Entrées : schema/schema.sql
          data/raw/hours/category_hours.csv
          data/raw/hours/services_24h.csv
          data/raw/hours/hours_overrides.csv
          data/raw/hours/special_periods.csv
Base    : db/joraat_chifae.db  (scripts 14 et 20 lancés avant)

Comme le script 20 : on modifie le CONTENU des CSV, jamais leur structure ; le
script contrôle tout avant de toucher à la base, et peut être relancé sans risque.

Le module fournit aussi la fonction is_open(), que le backend réutilisera pour
répondre à « ce service est-il ouvert maintenant ? ».
"""
import re
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd

pd.set_option("display.width", 200)

# ==================================================
# 1. CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]
DB_FILE = BASE_DIR / "db" / "joraat_chifae.db"
SCHEMA_FILE = BASE_DIR / "schema" / "schema.sql"
HOURS_DIR = BASE_DIR / "data" / "raw" / "hours"
FILES = {
    "category_hours": (HOURS_DIR / "category_hours.csv",
                       ["category_code", "day_of_week", "open_time", "close_time", "evidence", "source"]),
    "services_24h": (HOURS_DIR / "services_24h.csv",
                     ["category_code", "service_code", "evidence", "source"]),
    "overrides": (HOURS_DIR / "hours_overrides.csv",
                  ["establishment_name", "category_code", "day_of_week", "open_time", "close_time",
                   "closed", "note"]),
    "special": (HOURS_DIR / "special_periods.csv",
                ["label", "start_date", "end_date", "open_time", "close_time", "note"]),
}
OPTIONAL = {"source", "note"}
EVIDENCE = {"officiel", "observe", "hypothese"}
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DAYS = ["", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


# ==================================================
# 2. FONCTION REUTILISABLE PAR LE BACKEND
# ==================================================

def is_open(connection, establishment_id: int, service_code: str, moment: datetime) -> dict:
    """Dit si un service d'un établissement est ouvert à un moment donné.

    Renvoie {"open": bool, "reason": str, "hours": [...]}. Ne tient pas compte des
    déclarations du staff (service_status) : c'est une autre information.
    """
    cur = connection.cursor()
    offered = cur.execute(
        "SELECT 1 FROM v_establishment_services WHERE establishment_id = ? AND service_code = ?",
        (establishment_id, service_code)).fetchone()
    if not offered:
        return {"open": False, "reason": "service non offert", "hours": []}
    if cur.execute(
            "SELECT 1 FROM v_establishment_services_24h WHERE establishment_id = ? AND service_code = ?",
            (establishment_id, service_code)).fetchone():
        return {"open": True, "reason": "service assuré 24h/24", "hours": ["24h/24"]}

    day = moment.isoweekday()
    hhmm = moment.strftime("%H:%M")
    slots = cur.execute("""
        SELECT open_time, close_time FROM v_establishment_hours
        WHERE establishment_id = ? AND day_of_week = ? ORDER BY open_time
    """, (establishment_id, day)).fetchall()
    special = cur.execute("""
        SELECT label, open_time, close_time FROM special_hours_periods
        WHERE start_date <= ? AND end_date >= ? ORDER BY start_date DESC LIMIT 1
    """, (moment.date().isoformat(), moment.date().isoformat())).fetchone()
    if special and slots:                       # ex. Ramadan : mêmes jours, autres heures
        slots = [(special[1], special[2])]
    hours = [f"{o}-{c}" for o, c in slots]
    if not slots:
        return {"open": False, "reason": f"fermé le {DAYS[day]}", "hours": []}
    for o, c in slots:
        if o <= hhmm < c:
            label = f" (horaires {special[0]})" if special else ""
            return {"open": True, "reason": f"ouvert{label}", "hours": hours}
    return {"open": False, "reason": "en dehors des horaires", "hours": hours}


# ==================================================
# 3. CONTROLE DES FICHIERS CSV
# ==================================================

def load_and_check(known_services: set, known_categories: set):
    data, errors = {}, []
    for key, (path, columns) in FILES.items():
        if not path.exists():
            errors.append(f"Fichier introuvable : {path}")
            continue
        df = pd.read_csv(path, encoding="utf-8", dtype=str).fillna("")
        data[key] = df
        name = path.name
        if list(df.columns) != columns:
            errors.append(f"{name} : colonnes {list(df.columns)}, attendues {columns}")
            continue
        for i, row in df.iterrows():
            line = i + 2
            closed = "closed" in columns and row["closed"] == "1"
            if "closed" in columns and row["closed"] not in ("0", "1"):
                errors.append(f"{name} ligne {line} : 'closed' doit valoir 0 ou 1")
            if closed and (row["open_time"] or row["close_time"]):
                errors.append(f"{name} ligne {line} : jour fermé (closed = 1) sans heures attendu")
            for col in columns:
                if col in ("open_time", "close_time") and closed:
                    continue
                if col not in OPTIONAL and row[col].strip() == "":
                    errors.append(f"{name} ligne {line} : '{col}' vide")
            if "day_of_week" in columns and row["day_of_week"] not in {str(d) for d in range(1, 8)}:
                errors.append(f"{name} ligne {line} : jour '{row['day_of_week']}' (1 = lundi ... 7 = dimanche)")
            if "open_time" in columns and not closed:
                o, c = row["open_time"], row["close_time"]
                if not (TIME_RE.match(o) and TIME_RE.match(c)):
                    errors.append(f"{name} ligne {line} : heure au format HH:MM attendue ('{o}', '{c}')")
                elif o >= c:
                    errors.append(f"{name} ligne {line} : ouverture {o} après fermeture {c} "
                                  "(découper un horaire de nuit sur deux jours)")
            if "evidence" in columns and row["evidence"] not in EVIDENCE:
                errors.append(f"{name} ligne {line} : preuve '{row['evidence']}' interdite")
            if "category_code" in columns and row["category_code"] not in known_categories:
                errors.append(f"{name} ligne {line} : catégorie inconnue '{row['category_code']}'")
            if "service_code" in columns and row["service_code"] not in known_services:
                errors.append(f"{name} ligne {line} : service inconnu '{row['service_code']}'")
            if "start_date" in columns:
                s, e = row["start_date"], row["end_date"]
                if not (DATE_RE.match(s) and DATE_RE.match(e)):
                    errors.append(f"{name} ligne {line} : date au format AAAA-MM-JJ attendue")
                elif e < s:
                    errors.append(f"{name} ligne {line} : fin avant début")

    if "category_hours" in data and not errors:
        dup = data["category_hours"].duplicated(["category_code", "day_of_week", "open_time"])
        errors += [f"category_hours.csv : créneau en double {r.category_code} jour {r.day_of_week}"
                   for _, r in data["category_hours"][dup].iterrows()]
    if "services_24h" in data and not errors:
        dup = data["services_24h"].duplicated(["category_code", "service_code"])
        errors += [f"services_24h.csv : en double {r.category_code} → {r.service_code}"
                   for _, r in data["services_24h"][dup].iterrows()]
    return data, errors


# ==================================================
# 4. PROGRAMME PRINCIPAL
# ==================================================

def main() -> int:
    for path in (DB_FILE, SCHEMA_FILE):
        if not path.exists():
            raise FileNotFoundError(f"Fichier introuvable : {path}")

    connection = sqlite3.connect(DB_FILE)
    try:
        cur = connection.cursor()
        present = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "services" not in present:
            print("[ERREUR] Table 'services' absente : lancez d'abord le script 20.")
            return 1
        known_services = {r[0] for r in cur.execute("SELECT service_code FROM services")}
        known_categories = {r[0] for r in cur.execute(
            "SELECT DISTINCT category_code FROM health_establishments")}

        data, errors = load_and_check(known_services, known_categories)
        if errors:
            print("\n========== FICHIERS CSV REFUSÉS ==========")
            for e in errors:
                print("  [ERREUR]", e)
            print("\nRien n'a été modifié dans la base. Corrigez les CSV puis relancez.")
            return 1
        print("[OK] Fichiers CSV conformes (colonnes, jours, heures, catégories, services)")

        # 4.1 Créer les tables manquantes, puis tout recharger depuis les CSV
        connection.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
        cur.execute("PRAGMA foreign_keys = ON")
        for table in ("category_hours", "category_services_24h", "establishment_hours",
                      "special_hours_periods"):
            cur.execute(f"DELETE FROM {table}")

        ch = data["category_hours"]
        cur.executemany("""
            INSERT INTO category_hours (category_code, day_of_week, open_time, close_time, evidence, source)
            VALUES (?, ?, ?, ?, ?, ?)
        """, [(r.category_code, int(r.day_of_week), r.open_time, r.close_time, r.evidence,
               r.source or None) for r in ch.itertuples()])

        s24 = data["services_24h"]
        cur.executemany("""
            INSERT INTO category_services_24h (category_code, service_code, evidence, source)
            VALUES (?, ?, ?, ?)
        """, [(r.category_code, r.service_code, r.evidence, r.source or None) for r in s24.itertuples()])

        problems, applied = [], 0
        for r in data["overrides"].itertuples():
            match = cur.execute(
                "SELECT establishment_id FROM health_establishments WHERE establishment_name = ? "
                "AND category_code = ?", (r.establishment_name, r.category_code)).fetchall()
            if len(match) != 1:
                problems.append(f"{r.establishment_name} ({r.category_code}) : "
                                f"{len(match)} établissement(s) trouvé(s)")
                continue
            closed = r.closed == "1"
            cur.execute("""
                INSERT INTO establishment_hours
                    (establishment_id, day_of_week, open_time, close_time, closed, note)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (match[0][0], int(r.day_of_week), None if closed else r.open_time,
                  None if closed else r.close_time, int(closed), r.note or None))
            applied += 1

        cur.executemany("""
            INSERT INTO special_hours_periods (label, start_date, end_date, open_time, close_time, note)
            VALUES (?, ?, ?, ?, ?, ?)
        """, [(r.label, r.start_date, r.end_date, r.open_time, r.close_time, r.note or None)
              for r in data["special"].itertuples()])

        if problems:
            connection.rollback()
            for p in problems:
                print("  [ERREUR]", p)
            print("Rien n'a été enregistré.")
            return 1
        connection.commit()

        # ==================================================
        # 5. BILAN
        # ==================================================
        cats_without = cur.execute("""
            SELECT DISTINCT he.category_code FROM health_establishments he
            WHERE NOT EXISTS (SELECT 1 FROM v_establishment_hours h
                              WHERE h.establishment_id = he.establishment_id)
        """).fetchall()
        n24 = cur.execute("""
            SELECT s.service_name, COUNT(*) FROM v_establishment_services_24h v
            JOIN services s USING (service_code) GROUP BY s.service_name ORDER BY 2 DESC
        """).fetchall()

        print("\n========== BILAN DES HORAIRES ==========")
        print("Créneaux par catégorie            :", len(ch),
              f"({ch['category_code'].nunique()} catégories)")
        print("  dont par niveau de preuve       :", ch["evidence"].value_counts().to_dict())
        print("Services 24h/24 (par catégorie)   :", len(s24))
        print("Horaires propres à un établissement :", applied)
        print("Périodes spéciales (ex. Ramadan)  :", len(data["special"]))
        print("Catégories sans horaires          :", [c[0] for c in cats_without] or "aucune")
        print("\nÉtablissements assurant un service 24h/24 :")
        for name, n in n24:
            print(f"  {name:<32} {n}")

        # Exemple : un mardi à 10 h et un samedi à 22 h
        moments = [datetime(2026, 12, 8, 10, 0), datetime(2026, 12, 12, 22, 0)]
        print("\n========== EXEMPLE : VACCINATION ET ACCOUCHEMENT À LARACHE ==========")
        for service in ("VACCINATION", "ACCOUCHEMENT"):
            ids = cur.execute("""
                SELECT he.establishment_id, he.establishment_name, he.category_code
                FROM v_establishment_services v
                JOIN health_establishments he USING (establishment_id)
                JOIN physical_locations pl ON pl.location_id = he.location_id
                WHERE v.service_code = ? AND pl.province = 'Larache'
                ORDER BY he.category_code DESC LIMIT 2
            """, (service,)).fetchall()
            for eid, name, cat in ids:
                states = [is_open(connection, eid, service, m) for m in moments]
                print(f"  {service:<13} {name:<14} ({cat:<5}) "
                      f"mardi 10h : {states[0]['reason']:<24} samedi 22h : {states[1]['reason']}")

        print("\nHoraires d'ouverture importés avec succès !")
        return 0

    except Exception as error:
        connection.rollback()
        print("\nErreur lors de l'import des horaires :")
        print(error)
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    sys.exit(main())
