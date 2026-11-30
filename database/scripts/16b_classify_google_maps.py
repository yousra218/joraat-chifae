#!/usr/bin/env python3
"""
16b_classify_google_maps.py
---------------------------
Trie les résultats des recherches Google Maps et produit les positions
utilisables par le script 17.

Contexte : chaque établissement (site) a été cherché une fois sur Google Maps
(requête dans google_maps_queries.csv). Pour chaque recherche, on a relevé soit
la fiche ouverte par Google ("fiche"), soit le premier résultat de la liste
("liste"). Ces relevés bruts sont dans google_maps_raw.csv.

Ce script décide, pour chaque relevé, s'il est fiable :
  - rejeté  : hors région, établissement privé (clinique, pharmacie, cabinet...),
              nom sans rapport, ou résultat "périmé" (identique à la recherche
              précédente, Google n'ayant rien trouvé de nouveau) ;
  - haute   : fiche Google d'un établissement de santé portant le bon nom ;
  - moyenne : bon nom mais premier résultat d'une liste, nom générique
              ("Centre de santé") ou en arabe, ou nom d'hôpital pour un centre ;
  - faible  : seulement la localité (village) ou un résultat générique de liste.

Entrées : data/raw/google_maps/google_maps_queries.csv
          data/raw/google_maps/google_maps_raw.csv
Sortie  : data/raw/geocoding_google.csv  (lu par le script 17)

Le script 17 applique ensuite un dernier contrôle : un relevé n'est utilisé que
s'il est plus fiable que la position automatique et proche de la commune.
"""
from __future__ import annotations

import csv
import importlib.util
import re
import sys
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GM_DIR = ROOT / "data" / "raw" / "google_maps"
QUERIES_FILE = GM_DIR / "google_maps_queries.csv"
RAW_FILE = GM_DIR / "google_maps_raw.csv"
OUT_FILE = ROOT / "data" / "raw" / "geocoding_google.csv"

# Réutilise la normalisation des noms du script 17 (accents, Beni/Bni, My/Moulay...)
_spec = importlib.util.spec_from_file_location(
    "geocode17", Path(__file__).resolve().parent / "17_geocode_establishments.py")
g = importlib.util.module_from_spec(_spec)
sys.modules["geocode17"] = g
_spec.loader.exec_module(g)

HEALTH = re.compile(
    r"health|oncolog|psychiatr|hospitalier|diagnostic|tuberculose|respiratoire|csca|"
    r"centre de sant|ctre de sant|centre sant|csr|csu|dispensaire|h[oô]pital|sant[ée]|"
    r"m[ée]dical|مركز|مستوصف|مستشفى|المركز|laboratoire|cdtmr|reproduction|"
    r"maison d.accouchement", re.I)
HEALTH_CAT = re.compile(r"Centre m[ée]dic|H[oô]pital|Dispensaire|Centre de sa|Laboratoire|"
                        r"Clinique acc", re.I)
PRIVATE = re.compile(
    r"clinique (?!acc)|^clinique|cabinet|\bdr\.\s|docteur|biologica|analyses|dental|dentaire|"
    r"nursing|addictologie|forest|for[eê]t|akdital|pharmacie|polyclinique|dialyse|fysio|"
    r"th[ée]rapie|centre commercial|h[oô]pital priv", re.I)
LOCALITY = re.compile(r"^ctre commune|^commune rurale", re.I)
ARABIC = re.compile(r"[؀-ۿ]")

# Mots trop génériques pour prouver qu'un résultat correspond au bon établissement
WEAK = {"laboratoire", "centre", "sante", "hopital", "dispensaire", "siaap", "cdtmr",
        "reference", "tetouan", "tanger", "larache"}
CITY = {"hoceima", "chefchaouen", "ouezzane", "tetouan", "tanger", "larache", "assilah",
        "fnideq", "mdiq", "martil", "ksar", "kebir", "kbir"}
# Catégories dont le nom officiel est générique : on reconnaît leur fonction
SPECIALTY = {"CRSR": r"reproducti", "CDTMR": r"tubercul|respiratoire|cdtmr|pneumo",
             "LSP": r"sant[ée] publique|[ée]pid[ée]miolog|siaap"}

# Cas vérifiés à la main lors des recherches (justification dans la note)
MANUAL = {
    308: (35.683883, -5.926266, "CHU Tanger (campus)", "moyenne",
          "même campus CHU que les autres hôpitaux Mohammed VI de Gueznaia"),
    309: (35.683883, -5.926266, "CHU Tanger (campus)", "moyenne",
          "même campus CHU que les autres hôpitaux Mohammed VI de Gueznaia"),
    310: (35.683883, -5.926266, "CHU Tanger (campus)", "moyenne",
          "même campus CHU que les autres hôpitaux Mohammed VI de Gueznaia"),
    313: (35.575650, -5.377840, "Hopital Psychiatrie (Tétouan)", "moyenne",
          "hôpital psychiatrique de Tétouan, nom Errazi non affiché"),
}


def ascii_lower(text: str) -> str:
    return g.ascii_fold(text).lower()


def variants(name: str) -> list[str]:
    """Variantes du nom qui contiennent au moins un mot distinctif."""
    return [v for v in g.name_variants(name) if set(v.split()) - WEAK]


def skeleton(word: str) -> str:
    """Squelette consonantique : 'moqrissat' et 'mokrisset' -> 'mkrsst'."""
    word = word.replace("q", "k").replace("ch", "sh").replace("kh", "k")
    return re.sub(r"[aeiouy]", "", word)


def token_match(est: str, res: str) -> bool:
    est_tokens = [t for t in est.split() if len(t) >= 4 and t not in
                  ("laboratoire", "centre", "sante", "hopital", "dispensaire", "siaap")]
    res_tokens = [t for t in res.split() if t not in ("rurale", "urban")]
    for a in est_tokens:
        for b in res_tokens:
            if SequenceMatcher(None, a, b).ratio() >= (0.8 if len(a) >= 5 else 0.85):
                return True
            if len(skeleton(a)) >= 4 and skeleton(a) == skeleton(b):
                return True
    return False


def digits(text: str) -> set[str]:
    return {t for t in g.tokens(text) if t.isdigit()}


def load():
    sites = {}
    with open(QUERIES_FILE, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            sites[int(r["site_id"])] = {
                "name": r["establishment_name"], "code": r["category_code"],
                "province": r["province"],
                "records": [(x.split(":")[0], int(x.split(":")[1]))
                            for x in r["records"].split(";")],
            }
    rows = {}
    with open(RAW_FILE, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            rows[int(r["site_id"])] = {
                "kind": "P" if r["result_type"] == "fiche" else "L",
                "lat": float(r["latitude"]), "lon": float(r["longitude"]),
                "name": r["result_name"], "cat": r["result_category"],
            }
    return sites, rows


# Bureau administratif d'une commune rurale : il est souvent installé dans la
# ville chef-lieu de la province, loin du territoire de la commune.
ADMIN_OFFICE = re.compile(r"^commune rurale", re.I)


def classify(site: dict, r: dict):
    """Retourne (confiance, précision, note) ou None si le relevé est rejeté."""
    if ADMIN_OFFICE.search(r["name"]):
        return None
    if not g.in_bbox(r["lat"], r["lon"]) or PRIVATE.search(r["name"] + " " + r["cat"]):
        return None
    rn = g.norm(r["name"])
    var = variants(site["name"])
    name_ok = g.best_similarity(var, [rn]) >= 0.75 or any(token_match(v, rn) for v in var)
    if name_ok and digits(r["name"]) and digits(r["name"]) != digits(site["name"]):
        name_ok = False
    spec = SPECIALTY.get(site["code"])
    if spec and re.search(spec, ascii_lower(r["name"]) + " " + r["name"].lower()):
        name_ok = True
    health = bool(HEALTH.search(r["name"]) or HEALTH_CAT.search(r["cat"])) \
        and not LOCALITY.search(r["name"])
    distinct = [t for t in g.tokens(r["name"]) if len(t) >= 3 and not re.match(
        r"^(urbain|urban|rurale?|niveau|2eme|avec|maison|accouchement|ctre|communautaire|"
        r"sante|centre)$", t)]
    generic = health and (not distinct or (bool(ARABIC.search(r["name"])) and
                                           not re.search(r"[a-z]{4}", ascii_lower(r["name"]))))
    hosp_mismatch = bool(re.search(r"h[oô]pital|hospital|مستشفى", r["name"], re.I)) \
        and g.expected_kind(site["code"]) != "hospital"

    if health and name_ok:
        conf = "haute" if r["kind"] == "P" and not hosp_mismatch else "moyenne"
        return conf, "etablissement", "nom d'hôpital pour un centre de santé" if hosp_mismatch else ""
    if health and generic and r["kind"] == "P":
        return "moyenne", "etablissement", "nom générique ou arabe, à vérifier"
    if health and generic:
        return "faible", "etablissement", "premier résultat de liste, nom générique"
    if not health and name_ok:
        return "faible", "localite", "position de la localité"
    return None


def main() -> int:
    sites, rows = load()
    n_raw = len(rows)
    dec = {i: classify(sites[i], r) for i, r in rows.items()}

    # Rattrapage : la recherche d'un autre site a fait apparaître celui-ci
    for i, site in sites.items():
        if dec.get(i) and dec[i][0] in ("haute", "moyenne"):
            continue
        _, plat, plon = g.PROVINCES[site["province"]]
        for j, r in rows.items():
            if j == i or not g.in_bbox(r["lat"], r["lon"]) \
                    or PRIVATE.search(r["name"] + " " + r["cat"]):
                continue
            if not (HEALTH.search(r["name"]) or HEALTH_CAT.search(r["cat"])):
                continue
            if g.haversine_km(plat, plon, r["lat"], r["lon"]) > 50:
                continue
            rn = " ".join(t for t in g.norm(r["name"]).split() if t not in CITY)
            var = [x for x in (" ".join(t for t in y.split() if t not in CITY)
                               for y in variants(site["name"])) if x]
            if g.best_similarity(var, [rn]) >= 0.75 or any(token_match(x, rn) for x in var):
                if not any(token_match(x, rn) for x in variants(sites[j]["name"])):
                    rows[i] = dict(r)
                    dec[i] = ("moyenne", "etablissement", "trouvé via une autre recherche")
                    break

    # Coordonnées répétées : quand Google ne trouve rien, la page garde le résultat
    # de la recherche précédente. On ne garde que le relevé légitime.
    groups = defaultdict(list)
    for i, d in dec.items():
        if d:
            groups[(round(rows[i]["lat"], 4), round(rows[i]["lon"], 4))].append(i)
    for ids in groups.values():
        if len(ids) < 2:
            continue
        good = [i for i in ids if dec[i][0] == "haute"]
        if good:
            keep = set(good)
        else:
            fresh = [i for i in ids if i - 1 not in ids]
            fiches = [i for i in fresh if rows[i]["kind"] == "P"]
            keep = {min(fiches or fresh or ids)}
        for i in ids:
            if i not in keep:
                dec[i] = None

    for i, (lat, lon, name, conf, note) in MANUAL.items():
        rows[i] = {"kind": "P", "lat": lat, "lon": lon, "name": name, "cat": ""}
        dec[i] = (conf, "etablissement", note)

    out, stats = [], defaultdict(int)
    for i in sorted(rows):
        d = dec[i]
        stats[d[0] if d else "rejeté"] += 1
        if not d:
            continue
        for dataset, rid in sites[i]["records"]:
            out.append([dataset, rid, f'{rows[i]["lat"]:.6f}', f'{rows[i]["lon"]:.6f}',
                        d[1], d[0], rows[i]["name"],
                        "Google Maps" + (" - " + d[2] if d[2] else "")])
    with open(OUT_FILE, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["dataset", "source_record_id", "latitude", "longitude", "geo_precision",
                    "geo_confidence", "geo_match_name", "note"])
        w.writerows(out)

    print(f"[INFO] {len(sites)} sites cherchés, {n_raw} relevés Google, "
          f"{len(MANUAL)} cas vérifiés à la main")
    print(f"[INFO] Classement des relevés : {dict(stats)}")
    print(f"[OK] {len(out)} lignes -> {OUT_FILE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())