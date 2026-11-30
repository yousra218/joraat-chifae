#!/usr/bin/env python3
"""
17_geocode_establishments.py
----------------------------
Ajoute latitude / longitude aux ESSP et hôpitaux de la région TTA.

Stratégie, pour chaque établissement (les lignes au même nom dans la même
commune, ex. CSU-2 + CRSR + CDTMR "Bir Anzarane", partagent le même point) :

  0. Ancrage : la commune est géocodée (Nominatim, cache) pour limiter la
     recherche à un rayon autour d'elle (8 km en urbain, 20 km en rural).
  1. OSM     : rapprochement flou du nom avec l'instantané OSM (script 16).
  2. Nominatim : recherche textuelle de l'établissement, puis de la localité
     qui porte son nom (fréquent pour les dispensaires ruraux).
  3. Repli   : centre de la commune (précision faible, à vérifier).
  4. Relevés Google Maps : data/raw/geocoding_google.csv, appliqués seulement
     s'ils sont plus fiables que le résultat automatique et proches de la commune.
  5. Corrections manuelles : data/raw/geocoding_overrides.csv (prioritaires).

Entrées  : data/processed/essp_tta.csv, data/processed/hospitals_tta.csv
           data/raw/osm/osm_health_tta.json
Sorties  : data/processed/essp_tta_geocoded.csv
           data/processed/hospitals_tta_geocoded.csv
           data/processed/geocoding_review.csv   (lignes à vérifier)
Cache    : data/cache/nominatim_cache.json        (relances instantanées)

Variable d'environnement conseillée (politique d'usage Nominatim) :
    NOMINATIM_EMAIL=vous@exemple.com

Usage :
    python scripts/17_geocode_establishments.py
    python scripts/17_geocode_establishments.py --no-nominatim   # OSM + cache seulement
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)
import requests

# --------------------------------------------------------------------------- #
# Chemins et paramètres
# --------------------------------------------------------------------------- #
ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
OSM_FILE = ROOT / "data" / "raw" / "osm" / "osm_health_tta.json"
NOMINATIM_CACHE = ROOT / "data" / "cache" / "nominatim_cache.json"
OVERRIDES_FILE = ROOT / "data" / "raw" / "geocoding_overrides.csv"
GOOGLE_FILE = ROOT / "data" / "raw" / "geocoding_google.csv"   # relevés Google Maps (optionnel)
REVIEW_FILE = PROCESSED / "geocoding_review.csv"

DATASETS = {
    "essp": ("essp_tta.csv", "essp_tta_geocoded.csv"),
    "hospitals": ("hospitals_tta.csv", "hospitals_tta_geocoded.csv"),
}

BBOX = (34.45, -6.40, 35.98, -3.55)  # sud, ouest, nord, est (= script 16)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_EMAIL = os.environ.get("NOMINATIM_EMAIL", "").strip()
USER_AGENT = f"joraat-chifae-geocoder/1.0 ({NOMINATIM_EMAIL or 'projet joraat-chifae'})"
NOMINATIM_DELAY_S = 1.1  # max 1 requête/seconde

URBAN_RADIUS_KM = 8.0
RURAL_RADIUS_KM = 20.0
PROVINCE_RADIUS_KM = 70.0

SCORE_HIGH = 0.90   # score à partir duquel un rapprochement OSM est "haute" confiance
SCORE_MIN = 0.80    # en dessous, on n'accepte pas le rapprochement par nom
NOMINATIM_ETAB_MIN = 0.75
NOMINATIM_PLACE_MIN = 0.85

# Nom à utiliser dans les requêtes + centre approximatif (lat, lon) de chaque
# préfecture/province, utilisé comme garde-fou et comme dernier repli.
PROVINCES = {
    "Al Hoceima":     ("Al Hoceïma",     35.05, -4.10),
    "Chefchaouen":    ("Chefchaouen",    35.10, -5.10),
    "Fahs-Anjra":     ("Fahs-Anjra",     35.75, -5.50),
    "Larache":        ("Larache",        35.10, -5.95),
    "Ouezzane":       ("Ouezzane",       34.80, -5.60),
    "Tanger Assilah": ("Tanger-Assilah", 35.65, -5.90),
    "Tetouan":        ("Tétouan",        35.50, -5.35),
    "Mdiq-Fnideq":    ("M'diq-Fnideq",   35.75, -5.35),
}
ARRONDISSEMENT_CITY = {"Tanger Assilah": "Tanger"}

HOSPITAL_CODES = {"HP", "HPr", "HR", "HIR", "CRO", "CPU", "HPsyR", "HPsyP"}
LAB_CODES = {"LSP"}

QUERY_PREFIX = {
    "hospital": "Hôpital",
    "lab": "Laboratoire",
    "primary": "Centre de santé",
}

OSM_NAME_KEYS = ("name", "name:fr", "name:en", "name:es", "alt_name", "alt_name:fr",
                 "official_name", "old_name", "short_name")

OUTPUT_COLUMNS = [
    "latitude", "longitude", "geo_source", "geo_precision", "geo_confidence",
    "geo_score", "geo_match_name", "osm_type", "osm_id", "geo_distance_km",
    "needs_review", "geo_note",
]

# --------------------------------------------------------------------------- #
# Normalisation des noms
# --------------------------------------------------------------------------- #
SYNONYMS = {
    "beni": "bni", "ouled": "oulad", "ouald": "oulad", "my": "moulay",
    "mly": "moulay", "s": "sidi", "sd": "sidi", "mohammed": "mohamed",
    "mohammad": "mohamed", "mohamad": "mohamed", "med": "mohamed",
    "mhd": "mohamed", "vi": "6", "v": "5", "ii": "2", "iii": "3",
}
GENERIC = {
    "centre", "center", "centro", "sante", "health", "de", "du", "des", "la",
    "le", "les", "l", "d", "et", "el", "al", "cs", "csu", "csr", "csc", "dr",
    "dispensaire", "rural", "urbain", "urbaine", "niveau", "hopital", "hospital",
    "hospitalier", "provincial", "regional", "proximite", "chp", "chr", "chu",
    "hp", "hpr", "mun", "arrond", "clinique", "clinic", "medical", "medicale",
    "c", "public", "publique",
}


def ascii_fold(text: str) -> str:
    return unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()


def tokens(text: str, drop_generic: bool = True) -> list[str]:
    text = re.sub(r"[^a-z0-9]+", " ", ascii_fold(text).lower())
    out = []
    for tok in text.split():
        tok = SYNONYMS.get(tok, tok)
        if drop_generic and tok in GENERIC:
            continue
        out.append(tok)
    return out


def norm(text: str) -> str:
    """Nom réduit à ses mots distinctifs ("Centre de Santé Bni Hadifa" -> "bni hadifa")."""
    kept = tokens(text)
    return " ".join(kept) if kept else " ".join(tokens(text, drop_generic=False))


def name_variants(name: str) -> list[str]:
    """Nom complet + partie hors parenthèses + partie entre parenthèses."""
    variants = {norm(name)}
    outside = re.sub(r"\(.*?\)", " ", name)
    variants.add(norm(outside))
    for inside in re.findall(r"\((.*?)\)", name):
        variants.add(norm(inside))
    return [v for v in variants if v]


def similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ta, tb = a.split(), b.split()
    # "Mohamed 5" n'est pas "Mohamed 6", "Bni Bouayach" n'est pas "Bni Bouayach 2"
    if {t for t in ta if t.isdigit()} != {t for t in tb if t.isdigit()}:
        return 0.5
    score = max(
        SequenceMatcher(None, a, b).ratio(),
        SequenceMatcher(None, " ".join(sorted(ta)), " ".join(sorted(tb))).ratio(),
    )
    small, big = (set(ta), set(tb)) if len(ta) <= len(tb) else (set(tb), set(ta))
    if small and small <= big and len("".join(small)) >= 5:
        score = max(score, 0.85)  # inclusion : plausible mais à vérifier
    return round(score, 3)


def best_similarity(variants: list[str], candidates: list[str]) -> float:
    return max((similarity(v, c) for v in variants for c in candidates), default=0.0)


# --------------------------------------------------------------------------- #
# Géographie
# --------------------------------------------------------------------------- #
def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def in_bbox(lat, lon) -> bool:
    s, w, n, e = BBOX
    return s <= lat <= n and w <= lon <= e


def commune_parts(commune: str) -> tuple[str, bool, bool]:
    """'Ksar El Kebir (Mun.)' -> ('Ksar El Kebir', urbain=True, arrondissement=False)."""
    low = commune.lower()
    is_arrond = "(arrond" in low
    is_urban = is_arrond or "(mun" in low
    clean = re.sub(r"\s*\(\s*(mun|arrond)\.?\s*\)\s*", " ", commune, flags=re.I).strip()
    return clean, is_urban, is_arrond


def expected_kind(code: str) -> str:
    if code in HOSPITAL_CODES:
        return "hospital"
    if code in LAB_CODES:
        return "lab"
    return "primary"


def osm_kind(tags: dict) -> str:
    value = tags.get("amenity") or tags.get("healthcare") or ""
    if value == "hospital":
        return "hospital"
    if value == "laboratory":
        return "lab"
    return "primary"


def kind_penalty(expected: str, found: str) -> float:
    if expected == found:
        return 0.0
    if "hospital" in (expected, found):
        return 0.12
    return 0.05


# --------------------------------------------------------------------------- #
# Sources
# --------------------------------------------------------------------------- #
def load_osm() -> list[dict]:
    if not OSM_FILE.exists():
        sys.exit(f"[ERREUR] {OSM_FILE.relative_to(ROOT)} introuvable : lancez d'abord "
                 "scripts/16_fetch_osm_health.py")
    snapshot = json.loads(OSM_FILE.read_text(encoding="utf-8"))
    items = []
    for el in snapshot["elements"]:
        tags = el.get("tags", {})
        lat = el.get("lat", el.get("center", {}).get("lat"))
        lon = el.get("lon", el.get("center", {}).get("lon"))
        if lat is None or lon is None:
            continue
        names = [tags[k] for k in OSM_NAME_KEYS if tags.get(k)]
        norms = sorted({norm(n) for n in names} - {""})
        if not norms:  # sans nom latin exploitable (ex. nom arabe seul)
            continue
        items.append({
            "osm_type": el["type"], "osm_id": el["id"], "lat": lat, "lon": lon,
            "name": tags.get("name:fr") or tags.get("name") or names[0],
            "norms": norms, "kind": osm_kind(tags),
        })
    print(f"[INFO] OSM : {len(snapshot['elements'])} objets, {len(items)} avec un nom latin "
          f"(instantané du {snapshot.get('fetched_at')})")
    return items


class Nominatim:
    """Client Nominatim avec cache disque et limitation de débit."""

    def __init__(self, cache_path: Path, online: bool = True):
        self.cache_path = cache_path
        self.online = online
        self.cache: dict = {}
        if cache_path.exists():
            self.cache = json.loads(cache_path.read_text(encoding="utf-8"))
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self._last_call = 0.0
        self.calls = 0

    def search(self, query: str) -> list[dict]:
        key = " ".join(query.lower().split())
        if key in self.cache:
            return self.cache[key]
        if not self.online:
            return []
        s, w, n, e = BBOX
        params = {
            "q": query, "format": "jsonv2", "countrycodes": "ma", "limit": 5,
            "viewbox": f"{w},{n},{e},{s}", "bounded": 1, "accept-language": "fr",
        }
        if NOMINATIM_EMAIL:
            params["email"] = NOMINATIM_EMAIL
        for attempt in range(1, 4):
            wait = NOMINATIM_DELAY_S - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()
            try:
                r = self.session.get(NOMINATIM_URL, params=params, timeout=30)
                if r.status_code == 429 or r.status_code >= 500:
                    time.sleep(10 * attempt)
                    continue
                r.raise_for_status()
                results = r.json()
                break
            except (requests.RequestException, ValueError) as exc:
                print(f"[WARN] Nominatim '{query}' : {exc}")
                time.sleep(5 * attempt)
        else:
            return []  # échec : non mis en cache, sera retenté au prochain lancement
        slim = [{k: res.get(k) for k in ("lat", "lon", "name", "display_name", "category",
                                         "type", "osm_type", "osm_id")} for res in results]
        self.cache[key] = slim
        self.calls += 1
        if self.calls % 25 == 0:
            self.save()
            print(f"[INFO] Nominatim : {self.calls} requêtes effectuées...")
        return slim

    def save(self):
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(
            json.dumps(self.cache, ensure_ascii=False, indent=1, sort_keys=True),
            encoding="utf-8")


# --------------------------------------------------------------------------- #
# Géocodage
# --------------------------------------------------------------------------- #
@dataclass
class Anchor:
    lat: float
    lon: float
    level: str        # "commune" | "province"
    label: str


@dataclass
class GeoResult:
    latitude: float | None = None
    longitude: float | None = None
    geo_source: str = "aucune"
    geo_precision: str = ""
    geo_confidence: str = "aucune"
    geo_score: float | None = None
    geo_match_name: str = ""
    osm_type: str = ""
    osm_id: str = ""
    geo_distance_km: float | None = None
    needs_review: bool = True
    geo_note: str = ""
    notes: list = field(default_factory=list)

    def as_row(self) -> dict:
        row = {c: getattr(self, c) for c in OUTPUT_COLUMNS}
        row["geo_note"] = "; ".join(dict.fromkeys(self.notes))
        return row


def province_anchor(province: str) -> Anchor:
    label, lat, lon = PROVINCES.get(province, (province, 35.3, -5.3))
    return Anchor(lat, lon, "province", f"province {label}")


def commune_anchor(province: str, commune: str, nomi: Nominatim) -> Anchor:
    clean, _, is_arrond = commune_parts(commune)
    prov = province_anchor(province)
    prov_label = PROVINCES.get(province, (province,))[0]
    if is_arrond and province in ARRONDISSEMENT_CITY:
        city = ARRONDISSEMENT_CITY[province]
        queries = [f"{clean}, {city}, Maroc", f"Arrondissement {clean}, {city}, Maroc"]
    else:
        queries = [f"{clean}, {prov_label}, Maroc", f"{clean}, Maroc"]
    target = norm(clean)
    for q in queries:
        for res in nomi.search(q):
            if res.get("category") not in ("boundary", "place"):
                continue
            lat, lon = float(res["lat"]), float(res["lon"])
            if haversine_km(lat, lon, prov.lat, prov.lon) > PROVINCE_RADIUS_KM:
                continue  # homonyme hors province
            if similarity(target, norm(res.get("name") or "")) < 0.7:
                continue
            return Anchor(lat, lon, "commune", res.get("display_name", q))
    return prov


def geocode(name: str, code: str, commune: str, province: str, anchor: Anchor,
            osm: list[dict], nomi: Nominatim) -> GeoResult:
    clean, is_urban, _ = commune_parts(commune)
    kind = expected_kind(code)
    variants = name_variants(name)
    radius = (URBAN_RADIUS_KM if is_urban else RURAL_RADIUS_KM) \
        if anchor.level == "commune" else PROVINCE_RADIUS_KM
    res = GeoResult()
    if anchor.level == "province":
        res.notes.append("commune non localisée, recherche élargie à la province")

    # 1. OSM ---------------------------------------------------------------
    candidates = []
    for item in osm:
        dist = haversine_km(anchor.lat, anchor.lon, item["lat"], item["lon"])
        if dist > radius:
            continue
        score = best_similarity(variants, item["norms"]) - kind_penalty(kind, item["kind"])
        if score >= SCORE_MIN:
            candidates.append((round(score, 3), dist, item))
    if candidates:
        candidates.sort(key=lambda c: (-c[0], c[1]))
        score, dist, item = candidates[0]
        ambiguous = any(
            s >= score - 0.03 and haversine_km(item["lat"], item["lon"], o["lat"], o["lon"]) > 0.5
            for s, _, o in candidates[1:]
        )
        res.latitude, res.longitude = item["lat"], item["lon"]
        res.geo_source, res.geo_precision = "osm", "etablissement"
        res.geo_score, res.geo_match_name = score, item["name"]
        res.osm_type, res.osm_id = item["osm_type"], str(item["osm_id"])
        res.geo_distance_km = round(dist, 2)
        high = score >= SCORE_HIGH and not ambiguous and anchor.level == "commune"
        res.geo_confidence = "haute" if high else "moyenne"
        if ambiguous:
            res.notes.append(f"{len(candidates)} objets OSM proches au nom similaire")
        return res

    # 2. Nominatim : établissement puis localité ---------------------------
    prov_label = PROVINCES.get(province, (province,))[0]
    queries = [
        f"{QUERY_PREFIX[kind]} {name}, {clean}, Maroc",
        f"{name}, {clean}, {prov_label}, Maroc",
    ]
    best_etab, best_place = None, None
    for q in queries:
        for hit in nomi.search(q):
            lat, lon = float(hit["lat"]), float(hit["lon"])
            dist = haversine_km(anchor.lat, anchor.lon, lat, lon)
            if dist > radius:
                continue
            hit_name = hit.get("name") or (hit.get("display_name") or "").split(",")[0]
            score = best_similarity(variants, [norm(hit_name)])
            is_health = hit.get("category") in ("amenity", "healthcare") and \
                hit.get("type") in ("hospital", "clinic", "doctors", "doctor", "centre",
                                    "laboratory")
            cand = (score, dist, lat, lon, hit, hit_name)
            if is_health and score >= NOMINATIM_ETAB_MIN:
                if best_etab is None or score > best_etab[0]:
                    best_etab = cand
            elif hit.get("category") in ("place", "boundary") and score >= NOMINATIM_PLACE_MIN:
                if best_place is None or score > best_place[0]:
                    best_place = cand
    chosen = best_etab or best_place
    if chosen:
        score, dist, lat, lon, hit, hit_name = chosen
        res.latitude, res.longitude = lat, lon
        res.geo_source = "nominatim"
        res.geo_precision = "etablissement" if best_etab else "localite"
        res.geo_confidence = "moyenne" if best_etab else "faible"
        res.geo_score, res.geo_match_name = round(score, 3), hit_name
        res.osm_type, res.osm_id = hit.get("osm_type") or "", str(hit.get("osm_id") or "")
        res.geo_distance_km = round(dist, 2)
        if not best_etab:
            res.notes.append("position de la localité, pas du bâtiment")
        return res

    # 3. Repli : centre de la commune / province ---------------------------
    res.latitude, res.longitude = anchor.lat, anchor.lon
    res.geo_source = f"centroide_{anchor.level}"
    res.geo_precision = anchor.level
    res.geo_confidence = "faible" if anchor.level == "commune" else "tres_faible"
    res.geo_match_name = anchor.label
    res.geo_distance_km = 0.0
    res.notes.append("établissement non trouvé : position approximative")
    return res


def load_overrides() -> pd.DataFrame:
    if not OVERRIDES_FILE.exists():
        OVERRIDES_FILE.parent.mkdir(parents=True, exist_ok=True)
        OVERRIDES_FILE.write_text("dataset,source_record_id,latitude,longitude,note\n",
                                  encoding="utf-8")
        print(f"[INFO] Modèle de corrections créé : {OVERRIDES_FILE.relative_to(ROOT)}")
    ov = pd.read_csv(OVERRIDES_FILE, encoding="utf-8-sig", dtype={"dataset": str})
    ov = ov.dropna(subset=["dataset", "source_record_id", "latitude", "longitude"])
    ok = ov.apply(lambda r: in_bbox(float(r.latitude), float(r.longitude)), axis=1) \
        if len(ov) else pd.Series(dtype=bool)
    for _, bad in ov[~ok].iterrows():
        print(f"[WARN] Correction ignorée (hors région) : {bad.dataset} "
              f"#{bad.source_record_id} ({bad.latitude}, {bad.longitude})")
    return ov[ok] if len(ov) else ov


def main() -> int:
    parser = argparse.ArgumentParser(description="Géocodage des établissements TTA")
    parser.add_argument("--no-nominatim", action="store_true",
                        help="ne pas interroger Nominatim (OSM + cache uniquement)")
    parser.add_argument("--datasets", nargs="+", choices=list(DATASETS),
                        default=list(DATASETS))
    args = parser.parse_args()

    osm = load_osm()
    nomi = Nominatim(NOMINATIM_CACHE, online=not args.no_nominatim)
    overrides = load_overrides()

    frames = {}
    for ds in args.datasets:
        src, _ = DATASETS[ds]
        df = pd.read_csv(PROCESSED / src, encoding="utf-8-sig")
        df.insert(0, "dataset", ds)
        frames[ds] = df
    all_rows = pd.concat(frames.values(), ignore_index=True)

    anchors: dict[tuple[str, str], Anchor] = {}
    results: dict[tuple, GeoResult] = {}
    try:
        communes = all_rows[["province", "commune"]].drop_duplicates().itertuples(index=False)
        communes = list(communes)
        print(f"[INFO] Localisation de {len(communes)} communes...")
        for province, commune in communes:
            anchors[(province, commune)] = commune_anchor(province, commune, nomi)
        missing = sum(1 for a in anchors.values() if a.level != "commune")
        print(f"[INFO] Communes localisées : {len(anchors) - missing}/{len(anchors)}")

        keys = {}
        for idx, r in all_rows.iterrows():
            key = (r.province, r.commune, norm(r.establishment_name),
                   expected_kind(r.category_code))
            keys[idx] = key
        unique: dict[tuple, int] = {}
        for idx, key in keys.items():
            unique.setdefault(key, idx)
        print(f"[INFO] Géocodage de {len(unique)} sites distincts "
              f"({len(all_rows)} lignes)...")
        for n, (key, idx) in enumerate(unique.items(), 1):
            r = all_rows.loc[idx]
            results[key] = geocode(r.establishment_name, r.category_code, r.commune,
                                   r.province, anchors[(r.province, r.commune)], osm, nomi)
            if n % 50 == 0:
                print(f"[INFO]   {n}/{len(unique)}")
    finally:
        nomi.save()

    # Un même objet OSM attribué à des sites aux noms différents -> à vérifier
    by_osm: dict[str, set] = {}
    for key, res in results.items():
        if res.osm_id:
            by_osm.setdefault(f"{res.osm_type}/{res.osm_id}", set()).add(key)
    for osm_ref, ks in by_osm.items():
        if len(ks) > 1:
            for k in ks:
                results[k].notes.append(f"objet OSM {osm_ref} partagé avec {len(ks) - 1} autre(s) site(s)")
                if results[k].geo_confidence == "haute":
                    results[k].geo_confidence = "moyenne"

    geo_rows = []
    for idx in all_rows.index:
        res = results[keys[idx]]
        res.needs_review = res.geo_confidence != "haute"
        geo_rows.append(res.as_row())
    geo = pd.DataFrame(geo_rows, index=all_rows.index)
    out = pd.concat([all_rows, geo], axis=1)

    # Relevés Google Maps : appliqués s'ils améliorent la confiance
    rank = {"aucune": 0, "tres_faible": 1, "faible": 2, "moyenne": 3, "haute": 4}
    google_applied = google_rejected = 0
    if GOOGLE_FILE.exists():
        gg = pd.read_csv(GOOGLE_FILE, encoding="utf-8-sig")
        for _, g in gg.iterrows():
            mask = (out["dataset"] == g.dataset) & \
                   (out["source_record_id"] == int(g.source_record_id))
            if not mask.any():
                continue
            cur = out[mask].iloc[0]
            if rank.get(g.geo_confidence, 0) <= rank.get(cur.geo_confidence, 0):
                continue
            anchor = anchors.get((cur.province, cur.commune))
            _, is_urban, _ = commune_parts(cur.commune)
            limit = (URBAN_RADIUS_KM if is_urban else RURAL_RADIUS_KM) * 1.5 \
                if anchor and anchor.level == "commune" else PROVINCE_RADIUS_KM
            dist = haversine_km(anchor.lat, anchor.lon, g.latitude, g.longitude) \
                if anchor else None
            if dist is not None and dist > limit:
                google_rejected += int(mask.sum())
                out.loc[mask, "geo_note"] = (str(cur.geo_note or "") +
                    f"; relevé Google écarté ({dist:.0f} km de la commune)").lstrip("; ")
                continue
            out.loc[mask, ["latitude", "longitude"]] = [float(g.latitude), float(g.longitude)]
            out.loc[mask, ["geo_source", "geo_precision", "geo_confidence"]] = \
                ["google_maps", g.geo_precision, g.geo_confidence]
            out.loc[mask, "geo_match_name"] = str(g.geo_match_name)
            out.loc[mask, ["osm_type", "osm_id"]] = ""
            out.loc[mask, "geo_score"] = None
            out.loc[mask, "geo_distance_km"] = round(dist, 2) if dist is not None else None
            out.loc[mask, "needs_review"] = g.geo_confidence != "haute"
            out.loc[mask, "geo_note"] = str(g.get("note", "") or "")
            google_applied += int(mask.sum())

    # Corrections manuelles (prioritaires)
    applied = 0
    for _, ov in overrides.iterrows():
        mask = (out["dataset"] == ov.dataset) & \
               (out["source_record_id"] == int(ov.source_record_id))
        if not mask.any():
            print(f"[WARN] Correction sans correspondance : {ov.dataset} #{ov.source_record_id}")
            continue
        out.loc[mask, ["latitude", "longitude"]] = [float(ov.latitude), float(ov.longitude)]
        out.loc[mask, ["geo_source", "geo_precision", "geo_confidence"]] = \
            ["manuel", "etablissement", "haute"]
        out.loc[mask, ["geo_score", "geo_distance_km"]] = None
        out.loc[mask, ["osm_type", "osm_id", "geo_match_name"]] = ""
        out.loc[mask, "needs_review"] = False
        out.loc[mask, "geo_note"] = str(ov.get("note", "") or "correction manuelle")
        applied += int(mask.sum())

    for col in ("latitude", "longitude"):
        out[col] = out[col].astype(float).round(6)

    for ds in args.datasets:
        _, dst = DATASETS[ds]
        part = out[out["dataset"] == ds].drop(columns="dataset")
        part.to_csv(PROCESSED / dst, index=False, encoding="utf-8")
        print(f"[OK] {PROCESSED.relative_to(ROOT) / dst} : {len(part)} lignes")

    review = out[out["needs_review"]].copy()
    review["google_maps"] = review.apply(
        lambda r: f"https://www.google.com/maps/search/?api=1&query={r.latitude},{r.longitude}"
        if pd.notna(r.latitude) else "", axis=1)
    cols = ["dataset", "source_record_id", "province", "commune", "establishment_name",
            "category_code", "latitude", "longitude", "geo_source", "geo_precision",
            "geo_confidence", "geo_match_name", "geo_note", "google_maps"]
    review[cols].to_csv(REVIEW_FILE, index=False, encoding="utf-8")

    print("\n=== Bilan ===")
    print(pd.crosstab(out["dataset"], out["geo_confidence"], margins=True, margins_name="total"))
    print(f"\nSources : {out['geo_source'].value_counts().to_dict()}")
    print(f"Relevés Google Maps appliqués : {google_applied} (écartés car trop loin : {google_rejected})")
    print(f"Corrections manuelles appliquées : {applied}")
    print(f"Requêtes Nominatim effectuées : {nomi.calls} (cache : {len(nomi.cache)} entrées)")
    print(f"[OK] {len(review)} lignes à vérifier -> {REVIEW_FILE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
    