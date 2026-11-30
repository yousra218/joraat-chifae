#!/usr/bin/env python3
"""
18_verify_geocoding.py
----------------------
Contrôle qualité du géocodage (script 17) et carte de contrôle.

Vérifie : coordonnées manquantes, points hors région, établissements trop loin
de leur commune, répartition des niveaux de confiance par province/catégorie.

Sortie : data/processed/geocoding_map.html (carte Leaflet, à ouvrir dans un navigateur)
Code retour 1 si une erreur bloquante est trouvée (utile en CI).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
FILES = {
    "essp": PROCESSED / "essp_tta_geocoded.csv",
    "hospitals": PROCESSED / "hospitals_tta_geocoded.csv",
}
MAP_FILE = PROCESSED / "geocoding_map.html"
BBOX = (34.45, -6.40, 35.98, -3.55)
MAX_DISTANCE_KM = 25.0

COLORS = {"haute": "#1a9850", "moyenne": "#fdae61", "faible": "#d73027",
          "tres_faible": "#7f0000", "aucune": "#555555"}


def main() -> int:
    frames = []
    for ds, path in FILES.items():
        if not path.exists():
            print(f"[ERREUR] {path.relative_to(ROOT)} absent : lancez le script 17.")
            return 1
        df = pd.read_csv(path, encoding="utf-8")
        df.insert(0, "dataset", ds)
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    errors = 0

    missing = df[df["latitude"].isna() | df["longitude"].isna()]
    print(f"[{'OK' if missing.empty else 'ERREUR'}] Coordonnées manquantes : {len(missing)}")
    errors += len(missing)

    s, w, n, e = BBOX
    located = df.dropna(subset=["latitude", "longitude"])
    outside = located[~located["latitude"].between(s, n) | ~located["longitude"].between(w, e)]
    print(f"[{'OK' if outside.empty else 'ERREUR'}] Points hors région : {len(outside)}")
    errors += len(outside)

    far = df[df["geo_distance_km"].fillna(0) > MAX_DISTANCE_KM]
    print(f"[{'OK' if far.empty else 'WARN'}] À plus de {MAX_DISTANCE_KM:.0f} km de leur "
          f"commune : {len(far)}")
    for _, r in far.iterrows():
        print(f"       - {r.dataset} #{r.source_record_id} {r.establishment_name} "
              f"({r.commune}) : {r.geo_distance_km} km")

    print("\n=== Confiance par province ===")
    print(pd.crosstab(df["province"], df["geo_confidence"], margins=True, margins_name="total"))
    print("\n=== Confiance par catégorie ===")
    print(pd.crosstab(df["category_code"], df["geo_confidence"], margins=True,
                      margins_name="total"))
    share = (df["geo_confidence"] == "haute").mean() * 100
    print(f"\nConfiance haute : {share:.1f} % ; à vérifier : {int(df['needs_review'].sum())} lignes")

    points = [
        {
            "lat": r.latitude, "lon": r.longitude, "c": COLORS.get(r.geo_confidence, "#555"),
            "t": f"<b>{r.establishment_name}</b><br>{r.category_name} ({r.category_code})"
                 f"<br>{r.commune}, {r.province}<br>Source : {r.geo_source} / "
                 f"{r.geo_precision} / confiance {r.geo_confidence}"
                 f"<br>#{r.source_record_id} ({r.dataset})",
        }
        for r in located.itertuples()
    ]
    legend = "".join(
        f'<div><span style="background:{c}"></span>{k}</div>' for k, c in COLORS.items())
    html = f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<title>Géocodage établissements de santé - TTA</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>html,body,#map{{height:100%;margin:0}}
.legend{{background:#fff;padding:8px 10px;font:13px sans-serif;border-radius:4px}}
.legend span{{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:6px}}</style>
</head><body><div id="map"></div><script>
const pts = {json.dumps(points, ensure_ascii=False)};
const map = L.map('map').setView([35.2, -5.2], 8);
// Fonds Esri : contrairement à tile.openstreetmap.org et CARTO, ils acceptent
// les pages ouvertes en local (file://). Le fond satellite aide à repérer
// les bâtiments des centres de santé ruraux.
const esri = 'https://server.arcgisonline.com/ArcGIS/rest/services/';
const plan = L.tileLayer(esri + 'World_Street_Map/MapServer/tile/{{z}}/{{y}}/{{x}}',
  {{attribution: 'Fond &copy; Esri', maxZoom: 19}}).addTo(map);
const sat = L.tileLayer(esri + 'World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}',
  {{attribution: 'Imagerie &copy; Esri, Maxar', maxZoom: 19}});
L.control.layers({{'Plan': plan, 'Satellite': sat}}).addTo(map);
pts.forEach(p => L.circleMarker([p.lat, p.lon], {{radius: 6, color: '#222', weight: 1,
  fillColor: p.c, fillOpacity: 0.9}}).bindPopup(p.t).addTo(map));
const lg = L.control({{position: 'bottomright'}});
lg.onAdd = () => {{ const d = L.DomUtil.create('div', 'legend');
  d.innerHTML = '<b>Confiance</b>{legend}'; return d; }};
lg.addTo(map);
</script></body></html>"""
    MAP_FILE.write_text(html, encoding="utf-8")
    print(f"[OK] Carte : {MAP_FILE.relative_to(ROOT)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
