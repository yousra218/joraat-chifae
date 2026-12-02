#!/usr/bin/env python3
"""
21_seed_test_data.py
--------------------
Remplit la base avec des DONNÉES DE TEST fictives pour développer et montrer
le backend et les applications :
  - comptes staff        (staff_accounts)
  - états des services   (service_status) : passés, en cours et à venir
  - réclamations         (patient_reports) : à chaque stade de traitement
  - avis                 (patient_reviews)

Règles :
  1. Les vraies données (établissements, positions, services) ne sont jamais
     modifiées : seules les 4 tables d'activité reçoivent des lignes.
  2. Les données de test sont reconnaissables :
       emails staff : ...@test.joraat-chifae.ma
       patients     : TEST-P0001, TEST-P0002...
  3. Elles suivent le catalogue : statuts, réclamations et avis ne portent que
     sur des services que l'établissement offre vraiment (vue
     v_establishment_services). Après une modification des CSV de services,
     relancer le script 20 puis ce script.
  4. Elles sont reproductibles : à chaque lancement, les anciennes données de
     test sont supprimées puis recréées à l'identique (graine aléatoire fixe).
     Seules les dates sont calculées à partir du jour du lancement, pour qu'il
     y ait toujours des indisponibilités en cours et à venir.

Usage :
    python scripts/21_seed_test_data.py              # (re)crée les données de test
    python scripts/21_seed_test_data.py --supprimer  # supprime les données de test
"""
import argparse
import hashlib
import os
import random
import sqlite3
import sys
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

# ==================================================
# 1. CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]
DB_FILE = BASE_DIR / "db" / "joraat_chifae.db"

SEED = 2026                          # même graine = mêmes données
TEST_DOMAIN = "@test.joraat-chifae.ma"
TEST_PATIENT_PREFIX = "TEST-P"
TEST_PASSWORD = "Test1234!"          # mot de passe de TOUS les comptes staff de test

STAFFED_PER_PROVINCE = 3             # établissements avec comptes staff, par province
N_REPORTS = 120
N_REVIEWS = 400
HISTORY_DAYS = 90                    # les données couvrent les 90 derniers jours

REASONS = {
    "indisponible": ["Médecin absent (congé)", "Sage-femme absente", "Appareil en panne",
                     "Travaux dans le service", "Rupture de vaccins", "Formation du personnel"],
    "perturbe": ["Effectif réduit", "Forte affluence", "Délai d'attente allongé",
                 "Appareil en maintenance partielle", "Horaires réduits"],
    "disponible": ["Service rétabli", "Retour du médecin", "Appareil réparé"],
}
REPORT_TEXTS = {
    "service_absent": ["Le service n'était pas assuré à mon arrivée.",
                       "On m'a dit que ce service n'existe pas ici.",
                       "Personne pour assurer la consultation ce matin."],
    "service_indisponible": ["Service fermé sans annonce.", "Indisponible depuis plusieurs jours.",
                             "On m'a demandé de revenir la semaine prochaine."],
    "equipement_en_panne": ["L'appareil de radiologie est en panne.",
                            "Le réfrigérateur des vaccins ne fonctionne pas.",
                            "Le tensiomètre est cassé."],
    "accueil": ["Accueil désagréable.", "Aucune information à l'accueil.",
                "Personne pour orienter les patients."],
    "attente": ["Plus de trois heures d'attente.", "Attente très longue sans explication.",
                "Rendez-vous non respecté."],
    "accessibilite": ["Pas de rampe pour fauteuil roulant.", "Route d'accès impraticable en hiver.",
                      "Pas de signalisation pour trouver le centre."],
    "emplacement_incorrect": ["L'établissement n'est pas à l'endroit indiqué sur la carte.",
                              "La carte m'a envoyé au centre de la commune, le centre de santé est ailleurs."],
    "autre": ["Toilettes inutilisables.", "Horaires affichés incorrects."],
}
REPORT_TYPE_WEIGHTS = {"service_absent": 18, "service_indisponible": 16, "equipement_en_panne": 12,
                       "accueil": 12, "attente": 18, "accessibilite": 8,
                       "emplacement_incorrect": 10, "autre": 6}
SERVICE_REPORT_TYPES = {"service_absent", "service_indisponible", "equipement_en_panne", "attente"}
RESOLUTIONS = ["Le service a été rétabli.", "Le patient a été recontacté et orienté.",
               "Équipement réparé.", "Information transmise à la direction.",
               "Réclamation non fondée après vérification.", "Position corrigée sur la carte."]
REVIEW_COMMENTS = {
    5: ["Très bon accueil, personnel attentionné.", "Rapide et efficace.", "Merci à toute l'équipe."],
    4: ["Bon accueil, attente un peu longue.", "Personnel compétent.", "Bien dans l'ensemble."],
    3: ["Correct, sans plus.", "Attente longue mais soins de qualité.", "Locaux à améliorer."],
    2: ["Attente très longue.", "Manque d'information.", "Propreté insuffisante."],
    1: ["Service non assuré.", "Très mauvaise expérience.", "Personne pour nous recevoir."],
}


# ==================================================
# 2. OUTILS
# ==================================================

def hash_password(password: str) -> str:
    """Empreinte du mot de passe, au même format que backend/app/core/security.py :
    pbkdf2_sha256$iterations$sel$empreinte"""
    iterations = 600_000
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"


def iso(dt) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S") if isinstance(dt, datetime) else dt.isoformat()


def random_moment(rng, today: date, days_back: int = HISTORY_DAYS) -> datetime:
    day = today - timedelta(days=rng.randint(0, days_back))
    return datetime(day.year, day.month, day.day, rng.randint(8, 18), rng.randint(0, 59))


def delete_test_data(cur) -> dict:
    """Supprime toutes les données de test, dans l'ordre imposé par les clés étrangères."""
    staff_ids = f"(SELECT staff_id FROM staff_accounts WHERE email LIKE '%{TEST_DOMAIN}')"
    counts = {}
    counts["patient_reviews"] = cur.execute(
        f"DELETE FROM patient_reviews WHERE patient_ref LIKE '{TEST_PATIENT_PREFIX}%'").rowcount
    counts["patient_reports"] = cur.execute(
        f"DELETE FROM patient_reports WHERE patient_ref LIKE '{TEST_PATIENT_PREFIX}%' "
        f"OR handled_by IN {staff_ids}").rowcount
    counts["service_status"] = cur.execute(
        f"DELETE FROM service_status WHERE declared_by IN {staff_ids}").rowcount
    counts["staff_accounts"] = cur.execute(
        f"DELETE FROM staff_accounts WHERE email LIKE '%{TEST_DOMAIN}'").rowcount
    return counts


# ==================================================
# 3. PROGRAMME PRINCIPAL
# ==================================================

def main() -> int:
    parser = argparse.ArgumentParser(description="Données de test JORAAT CHIFAE")
    parser.add_argument("--supprimer", action="store_true",
                        help="supprimer les données de test sans en recréer")
    args = parser.parse_args()

    if not DB_FILE.exists():
        raise FileNotFoundError(f"Base introuvable : {DB_FILE}")

    connection = sqlite3.connect(DB_FILE)
    try:
        cur = connection.cursor()
        cur.execute("PRAGMA foreign_keys = ON")

        needed = {"staff_accounts", "service_status", "patient_reports", "patient_reviews",
                  "v_establishment_services"}
        present = {r[0] for r in cur.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')")}
        if needed - present:
            print(f"[ERREUR] Tables absentes : {sorted(needed - present)}. "
                  "Lancez d'abord le script 20.")
            return 1

        # 3.1 Supprimer les anciennes données de test
        removed = delete_test_data(cur)
        print("[INFO] Anciennes données de test supprimées :", removed)
        if args.supprimer:
            connection.commit()
            print("Données de test supprimées.")
            return 0

        rng = random.Random(SEED)
        today = date.today()

        # 3.2 Lire les vraies données nécessaires
        establishments = cur.execute("""
            SELECT he.establishment_id, he.establishment_name, he.category_code,
                   COALESCE(pl.province, ''), COALESCE(pl.geo_confidence, '')
            FROM health_establishments he
            LEFT JOIN physical_locations pl ON pl.location_id = he.location_id
            ORDER BY he.establishment_id
        """).fetchall()
        offered = {}
        for eid, code in cur.execute(
                "SELECT establishment_id, service_code FROM v_establishment_services "
                "ORDER BY establishment_id, service_code"):
            offered.setdefault(eid, []).append(code)
        public = [e for e in establishments if offered.get(e[0])]   # sans les LSP
        if not public:
            print("[ERREUR] Aucun établissement n'offre de service. Lancez d'abord le script 20.")
            return 1
        info = {e[0]: e for e in public}

        # 3.3 Comptes staff : quelques établissements par province
        by_province = {}
        for e in public:
            by_province.setdefault(e[3] or "Inconnue", []).append(e)
        staffed = []
        for province in sorted(by_province):
            group = by_province[province]
            hospitals = [e for e in group if e[2] in ("HP", "HPr", "HR", "HIR")]
            centres = [e for e in group if e not in hospitals]
            pick = rng.sample(hospitals, min(1, len(hospitals)))
            pick += rng.sample(centres, min(STAFFED_PER_PROVINCE - len(pick), len(centres)))
            staffed.extend(pick)

        staff_by_est = {}
        test_password_hash = hash_password(TEST_PASSWORD)   # même mot de passe pour tous
        n = 0
        for e in staffed:
            for role in ("responsable", "agent"):
                n += 1
                cur.execute("""
                    INSERT INTO staff_accounts (establishment_id, full_name, email, role,
                                                password_hash, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (e[0], f"TEST {role.capitalize()} {e[1]}",
                      f"staff{n:03d}{TEST_DOMAIN}", role, test_password_hash,
                      iso(random_moment(rng, today, HISTORY_DAYS + 30))))
                staff_by_est.setdefault(e[0], []).append(cur.lastrowid)

        # 3.4 États des services, déclarés par le staff de l'établissement
        n_status = Counter()
        for e in staffed:
            eid = e[0]
            services = offered[eid]
            # une indisponibilité passée, une en cours, une à venir, une perturbation
            plans = [("passee", "indisponible", -40, -30), ("en_cours", "indisponible", -3, 7),
                     ("a_venir", "indisponible", 10, 20), ("en_cours", "perturbe", -1, 3)]
            chosen = rng.sample(services, min(len(plans), len(services)))
            for idx, (kind, status, start, end) in enumerate(plans):
                service = chosen[idx % len(chosen)]   # services différents si possible
                declared = today + timedelta(days=min(start, 0) - rng.randint(1, 5))
                cur.execute("""
                    INSERT INTO service_status (establishment_id, service_code, status, reason,
                                                start_at, end_at, declared_by, declared_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (eid, service, status, rng.choice(REASONS[status]),
                      iso(today + timedelta(days=start)), iso(today + timedelta(days=end)),
                      rng.choice(staff_by_est[eid]), iso(declared) + " 08:30:00"))
                n_status[kind + " " + status] += 1

        # 3.5 Réclamations des patients
        types = list(REPORT_TYPE_WEIGHTS)
        weights = list(REPORT_TYPE_WEIGHTS.values())
        low_precision = [e for e in public if e[4] in ("faible", "tres_faible")]
        staffed_ids = [e[0] for e in staffed]
        n_reports = Counter()
        for i in range(1, N_REPORTS + 1):
            rtype = rng.choices(types, weights)[0]
            if rtype == "emplacement_incorrect" and low_precision:
                eid = rng.choice(low_precision)[0]
            elif rng.random() < 0.7:                 # 70 % visent un établissement avec staff
                eid = rng.choice(staffed_ids)
            else:
                eid = rng.choice(public)[0]
            service = rng.choice(offered[eid]) if rtype in SERVICE_REPORT_TYPES else None
            created = random_moment(rng, today)

            staff = staff_by_est.get(eid)
            if staff:                                # traitée par le staff de CET établissement
                status = rng.choices(["recue", "en_cours", "resolue", "cloturee"], [3, 3, 3, 2])[0]
            else:
                status = "recue"                     # pas de staff : reste en attente
            handled_by = rng.choice(staff) if status != "recue" else None
            resolution = rng.choice(RESOLUTIONS) if status in ("resolue", "cloturee") else None
            updated = iso(created + timedelta(days=rng.randint(1, 10))) if handled_by else None
            if updated and updated > iso(datetime.now()):
                updated = iso(datetime.now())

            cur.execute("""
                INSERT INTO patient_reports (establishment_id, service_code, report_type,
                    description, status, resolution_note, patient_ref, handled_by,
                    created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (eid, service, rtype, rng.choice(REPORT_TEXTS[rtype]), status, resolution,
                  f"{TEST_PATIENT_PREFIX}{rng.randint(1, 300):04d}", handled_by,
                  iso(created), updated))
            n_reports[status] += 1

        # 3.6 Avis des patients
        for i in range(1, N_REVIEWS + 1):
            eid = rng.choice(public)[0]
            overall = rng.choices([1, 2, 3, 4, 5], [6, 10, 22, 35, 27])[0]
            near = lambda: max(1, min(5, overall + rng.choice([-1, 0, 0, 1])))
            cur.execute("""
                INSERT INTO patient_reviews (establishment_id, service_code, rating_overall,
                    rating_reception, rating_waiting, rating_cleanliness, rating_availability,
                    comment, patient_ref, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (eid, rng.choice(offered[eid]) if rng.random() < 0.7 else None, overall,
                  near(), max(1, near() - 1), near(), near(),
                  rng.choice(REVIEW_COMMENTS[overall]) if rng.random() < 0.8 else None,
                  f"{TEST_PATIENT_PREFIX}{rng.randint(1, 300):04d}",
                  iso(random_moment(rng, today))))

        # ==================================================
        # 4. CONTRÔLES DE COHÉRENCE (avant d'enregistrer)
        # ==================================================
        problems = []
        test_staff = f"(SELECT staff_id FROM staff_accounts WHERE email LIKE '%{TEST_DOMAIN}')"
        is_test = {   # on ne contrôle que les données de test : les vraies ne sont pas notre affaire
            "service_status": f"t.declared_by IN {test_staff}",
            "patient_reports": f"t.patient_ref LIKE '{TEST_PATIENT_PREFIX}%'",
            "patient_reviews": f"t.patient_ref LIKE '{TEST_PATIENT_PREFIX}%'",
        }
        for table, condition in is_test.items():
            bad = cur.execute(f"""
                SELECT COUNT(*) FROM {table} t
                WHERE {condition} AND t.service_code IS NOT NULL
                  AND NOT EXISTS (SELECT 1 FROM v_establishment_services v
                                  WHERE v.establishment_id = t.establishment_id
                                    AND v.service_code = t.service_code)
            """).fetchone()[0]
            if bad:
                problems.append(f"{table} : {bad} ligne(s) de test sur un service non offert")
        bad = cur.execute(f"""
            SELECT COUNT(*) FROM service_status st JOIN staff_accounts sa ON sa.staff_id = st.declared_by
            WHERE sa.email LIKE '%{TEST_DOMAIN}' AND sa.establishment_id <> st.establishment_id
        """).fetchone()[0]
        bad += cur.execute(f"""
            SELECT COUNT(*) FROM patient_reports pr JOIN staff_accounts sa ON sa.staff_id = pr.handled_by
            WHERE sa.email LIKE '%{TEST_DOMAIN}' AND sa.establishment_id <> pr.establishment_id
        """).fetchone()[0]
        if bad:
            problems.append(f"{bad} action(s) d'un staff de test sur un autre établissement")
        if problems:
            connection.rollback()
            for p in problems:
                print("[ERREUR]", p)
            print("Rien n'a été enregistré.")
            return 1

        connection.commit()

        # ==================================================
        # 5. BILAN
        # ==================================================
        current = cur.execute("""
            SELECT COUNT(*) FROM service_status
            WHERE start_at <= date('now') AND end_at >= date('now') AND status <> 'disponible'
              AND declared_by IN {test_staff}
        """.format(test_staff=test_staff)).fetchone()[0]
        avg = cur.execute(
            f"SELECT ROUND(AVG(rating_overall), 2) FROM patient_reviews "
            f"WHERE patient_ref LIKE '{TEST_PATIENT_PREFIX}%'").fetchone()[0]

        print("\n========== BILAN DES DONNÉES DE TEST ==========")
        print("Établissements avec staff        :", len(staffed),
              f"({len(by_province)} provinces)")
        print("Comptes staff                    :", n, "(1 responsable + 1 agent chacun)")
        print("États de services déclarés       :", sum(n_status.values()), dict(n_status))
        print("  dont en cours aujourd'hui      :", current)
        print("Réclamations                     :", N_REPORTS, dict(n_reports))
        print("Avis                             :", N_REVIEWS, f"(note moyenne {avg} / 5)")
        print("Contrôles de cohérence           : OK (services offerts, staff de son établissement)")
        print("\nExemples de comptes staff :")
        for name, email, est in cur.execute(f"""
                SELECT sa.full_name, sa.email, he.establishment_name
                FROM staff_accounts sa JOIN health_establishments he USING (establishment_id)
                WHERE sa.email LIKE '%{TEST_DOMAIN}' ORDER BY sa.staff_id LIMIT 4"""):
            print(f"  {email:<34} {name}")
        print(f"Mot de passe de tous les comptes de test : {TEST_PASSWORD}")
        print("\nDonnées de test créées avec succès !")
        return 0

    except Exception as error:
        connection.rollback()
        print("\nErreur lors de la création des données de test :")
        print(error)
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    sys.exit(main())