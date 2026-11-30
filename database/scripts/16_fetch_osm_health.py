#!/usr/bin/env python3
"""
16_fetch_osm_health.py
----------------------
Télécharge depuis OpenStreetMap (API Overpass) tous les établissements de santé
situés dans l'emprise de la région Tanger-Tétouan-Al Hoceïma.

Sortie : data/raw/osm/osm_health_tta.json  (instantané brut + métadonnées)

L'instantané est versionné dans git : le géocodage (script 17) reste ainsi
reproductible même si OSM évolue. Relancer avec --force pour le rafraîchir.

Données © contributeurs OpenStreetMap, licence ODbL.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
OUT_FILE = ROOT / "data" / "raw" / "osm" / "osm_health_tta.json"

# Emprise (sud, ouest, nord, est) couvrant les 8 préfectures/provinces de TTA.
# Elle déborde légèrement sur les régions voisines : le script 17 filtre
# ensuite par distance à la commune de chaque établissement.
BBOX = (34.45, -6.40, 35.98, -3.55)

OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

USER_AGENT = "joraat-chifae-geocoder/1.0"


def build_query(bbox: tuple[float, float, float, float]) -> str:
    s, w, n, e = bbox
    b = f"({s},{w},{n},{e})"
    return f"""
[out:json][timeout:180];
(
  nwr["amenity"~"^(hospital|clinic|doctors)$"]{b};
  nwr["healthcare"~"^(hospital|clinic|centre|doctor|laboratory|rehabilitation)$"]{b};
);
out center tags;
""".strip()


def fetch(query: str) -> dict:
    last_error = None
    for url in OVERPASS_URLS:
        for attempt in range(1, 3):
            try:
                print(f"[INFO] Requête Overpass -> {url} (essai {attempt})")
                r = requests.post(
                    url,
                    data={"data": query},
                    headers={"User-Agent": USER_AGENT},
                    timeout=240,
                )
                if r.status_code in (429, 502, 503, 504):
                    last_error = f"HTTP {r.status_code}"
                    time.sleep(10 * attempt)
                    continue
                r.raise_for_status()
                return r.json()
            except (requests.RequestException, ValueError) as exc:
                last_error = str(exc)
                time.sleep(5 * attempt)
    raise RuntimeError(f"Overpass indisponible ({last_error})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--force", action="store_true",
                        help="re-télécharger même si l'instantané existe déjà")
    args = parser.parse_args()

    if OUT_FILE.exists() and not args.force:
        meta = json.loads(OUT_FILE.read_text(encoding="utf-8"))
        print(f"[OK] Instantané déjà présent ({len(meta['elements'])} objets, "
              f"téléchargé le {meta['fetched_at']}). --force pour rafraîchir.")
        return 0

    query = build_query(BBOX)
    data = fetch(query)
    elements = data.get("elements", [])

    snapshot = {
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "OpenStreetMap via Overpass API",
        "license": "ODbL - © contributeurs OpenStreetMap",
        "bbox": BBOX,
        "query": query,
        "osm_base": data.get("osm3s", {}).get("timestamp_osm_base"),
        "elements": sorted(elements, key=lambda e: (e["type"], e["id"])),
    }
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1),
                        encoding="utf-8")

    kinds = Counter(
        el.get("tags", {}).get("amenity") or el.get("tags", {}).get("healthcare")
        for el in elements
    )
    named = sum(1 for el in elements if el.get("tags", {}).get("name"))
    print(f"[OK] {len(elements)} objets santé enregistrés dans {OUT_FILE.relative_to(ROOT)}")
    print(f"     dont {named} avec un nom ; répartition : {dict(kinds)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())