"""
Routes liées aux établissements : trouver ceux qui offrent un service, afficher une fiche.
"""
from datetime import datetime
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query

from app.database.connection import get_connection
from app.services.geo import distance_km
from app.services.opening_hours import DAYS, is_open

router = APIRouter(prefix="/establishments", tags=["Établissements"])


# ==================================================
# 1. RECHERCHE : quels établissements offrent ce service ?
# ==================================================
@router.get("")
def search_establishments(
    service: str = Query(..., description="Code du service, ex. ACCOUCHEMENT"),
    lat: float | None = Query(None, description="Latitude du patient"),
    lon: float | None = Query(None, description="Longitude du patient"),
    limit: int = Query(20, ge=1, le=100, description="Nombre maximum de résultats"),
):
    """Établissements qui offrent un service, du plus proche au plus loin si la position est donnée."""
    now = datetime.now()
    connection = get_connection()
    try:
        # 1. Le service existe-t-il ?
        found = connection.execute(
            "SELECT service_name FROM services WHERE service_code = ?", (service,)).fetchone()
        if not found:
            raise HTTPException(status_code=404, detail=f"Service inconnu : {service}")

        # 2. Établissements qui offrent ce service, avec position, note et état déclaré par le staff
        rows = connection.execute("""
            SELECT he.establishment_id, he.establishment_name, he.category_code, he.category_name,
                   pl.province, pl.commune, pl.latitude, pl.longitude, pl.geo_confidence,
                   (SELECT ROUND(AVG(r.rating_overall), 1) FROM patient_reviews r
                     WHERE r.establishment_id = he.establishment_id) AS rating,
                   (SELECT COUNT(*) FROM patient_reviews r
                     WHERE r.establishment_id = he.establishment_id) AS reviews_count,
                   st.status AS staff_status, st.reason AS staff_reason, st.end_at AS staff_until
            FROM v_establishment_services v
            JOIN health_establishments he ON he.establishment_id = v.establishment_id
            LEFT JOIN physical_locations pl ON pl.location_id = he.location_id
            LEFT JOIN service_status st ON st.status_id = (
                SELECT s.status_id FROM service_status s
                WHERE s.establishment_id = he.establishment_id
                  AND s.service_code = v.service_code
                  AND s.start_at <= :now AND (s.end_at IS NULL OR s.end_at >= :today)
                ORDER BY s.declared_at DESC LIMIT 1)
            WHERE v.service_code = :service
        """, {"service": service,
              "now": now.isoformat(sep=" ", timespec="seconds"),
              "today": now.date().isoformat()}).fetchall()

        # 3. Pour chacun : distance, ouvert ou fermé, disponibilité
        results = []
        for row in rows:
            item = dict(row)
            if lat is not None and lon is not None and row["latitude"] is not None:
                item["distance_km"] = round(distance_km(lat, lon, row["latitude"], row["longitude"]), 1)
            else:
                item["distance_km"] = None
            item["opening"] = is_open(connection, row["establishment_id"], service, now)
            item["available"] = row["staff_status"] != "indisponible"
            results.append(item)
    finally:
        connection.close()

    # 4. Tri : du plus proche au plus loin (ou par nom si pas de position)
    if lat is not None and lon is not None:
        results.sort(key=lambda r: (r["distance_km"] is None, r["distance_km"] or 0))
    else:
        results.sort(key=lambda r: r["establishment_name"])

    return {
        "service_code": service,
        "service_name": found["service_name"],
        "checked_at": now.isoformat(timespec="minutes"),
        "count": len(results),
        "results": results[:limit],
    }


# ==================================================
# 2. FICHE : tout savoir sur un établissement
# ==================================================

# Message affiché au patient selon la fiabilité de la position
POSITION_MESSAGES = {
    "haute": "Position vérifiée : vous pouvez vous y rendre directement.",
    "moyenne": "Position probable : vérifiez en arrivant sur place.",
    "faible": "Position approximative (commune ou village) : renseignez-vous sur place.",
    "tres_faible": "Position très approximative : appelez ou demandez votre chemin avant de partir.",
}


@router.get("/{establishment_id}")
def get_establishment(establishment_id: int):
    """Fiche complète d'un établissement : position, services, horaires, pannes, avis."""
    now = datetime.now()
    today = now.date().isoformat()
    connection = get_connection()
    try:
        # 1. Identité et position
        row = connection.execute("""
            SELECT he.establishment_id, he.establishment_name, he.category_code, he.category_name,
                   pl.province, pl.commune, pl.address, pl.latitude, pl.longitude,
                   pl.geo_confidence, pl.geo_precision, pl.geo_source, pl.geo_verified_at
            FROM health_establishments he
            LEFT JOIN physical_locations pl ON pl.location_id = he.location_id
            WHERE he.establishment_id = ?
        """, (establishment_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Établissement inconnu : {establishment_id}")

        # 2. Services offerts (avec 24h/24 ou non)
        services = connection.execute("""
            SELECT s.service_code, s.service_name, s.domain,
                   EXISTS (SELECT 1 FROM v_establishment_services_24h h
                           WHERE h.establishment_id = v.establishment_id
                             AND h.service_code = v.service_code) AS open_24h
            FROM v_establishment_services v
            JOIN services s ON s.service_code = v.service_code
            WHERE v.establishment_id = ?
            ORDER BY s.domain, s.service_name
        """, (establishment_id,)).fetchall()

        # 3. Horaires de la semaine (services de jour)
        hours = connection.execute("""
            SELECT day_of_week, open_time, close_time FROM v_establishment_hours
            WHERE establishment_id = ? ORDER BY day_of_week, open_time
        """, (establishment_id,)).fetchall()
        week = {name: [] for name in DAYS.values()}
        for h in hours:
            week[DAYS[h["day_of_week"]]].append(f"{h['open_time']}-{h['close_time']}")

        # 4. Pannes déclarées par le staff : en cours ou à venir
        alerts = connection.execute("""
            SELECT st.service_code, s.service_name, st.status, st.reason, st.start_at, st.end_at,
                   CASE WHEN st.start_at <= ? THEN 'en_cours' ELSE 'a_venir' END AS period
            FROM service_status st
            JOIN services s ON s.service_code = st.service_code
            WHERE st.establishment_id = ? AND st.status <> 'disponible'
              AND (st.end_at IS NULL OR st.end_at >= ?)
            ORDER BY st.start_at
        """, (now.isoformat(sep=" ", timespec="seconds"), establishment_id, today)).fetchall()

        # 5. Avis des patients : moyenne et 5 derniers commentaires
        rating = connection.execute("""
            SELECT COUNT(*) AS reviews_count,
                   ROUND(AVG(rating_overall), 1) AS overall,
                   ROUND(AVG(rating_reception), 1) AS reception,
                   ROUND(AVG(rating_waiting), 1) AS waiting,
                   ROUND(AVG(rating_cleanliness), 1) AS cleanliness,
                   ROUND(AVG(rating_availability), 1) AS availability
            FROM patient_reviews WHERE establishment_id = ?
        """, (establishment_id,)).fetchone()
        last_reviews = connection.execute("""
            SELECT rating_overall, comment, service_code, created_at
            FROM patient_reviews WHERE establishment_id = ?
            ORDER BY created_at DESC LIMIT 5
        """, (establishment_id,)).fetchall()
    finally:
        connection.close()

    return {
        "establishment_id": row["establishment_id"],
        "name": row["establishment_name"],
        "category_code": row["category_code"],
        "category_name": row["category_name"],
        "location": {
            "province": row["province"],
            "commune": row["commune"],
            "address": row["address"],
            "latitude": row["latitude"],
            "longitude": row["longitude"],
            "confidence": row["geo_confidence"],
            "precision": row["geo_precision"],
            "source": row["geo_source"],
            "verified_at": row["geo_verified_at"],
            "message": POSITION_MESSAGES.get(row["geo_confidence"], "Position inconnue."),
        },
        "services": [dict(s, open_24h=bool(s["open_24h"])) for s in services],
        "weekly_hours": week,
        "alerts": [dict(a) for a in alerts],
        "rating": dict(rating),
        "last_reviews": [dict(r) for r in last_reviews],
    }

    # ==================================================
# 3. GUIDAGE : comment aller du patient à l'établissement ?
# ==================================================

# Modes de déplacement acceptés par Google Maps
TRAVEL_MODES = {"driving": "voiture", "walking": "à pied", "transit": "transports en commun"}


@router.get("/{establishment_id}/directions")
def get_directions(
    establishment_id: int,
    lat: float = Query(..., description="Latitude du patient"),
    lon: float = Query(..., description="Longitude du patient"),
    mode: str = Query("driving", description="driving, walking ou transit"),
):
    """Lien Google Maps prêt à ouvrir, distance à vol d'oiseau et avertissement sur la position."""
    if mode not in TRAVEL_MODES:
        raise HTTPException(status_code=400, detail=f"Mode inconnu : {mode}. Choix : {list(TRAVEL_MODES)}")

    connection = get_connection()
    try:
        row = connection.execute("""
            SELECT he.establishment_name, pl.commune, pl.latitude, pl.longitude, pl.geo_confidence
            FROM health_establishments he
            LEFT JOIN physical_locations pl ON pl.location_id = he.location_id
            WHERE he.establishment_id = ?
        """, (establishment_id,)).fetchone()
    finally:
        connection.close()

    if not row:
        raise HTTPException(status_code=404, detail=f"Établissement inconnu : {establishment_id}")
    if row["latitude"] is None:
        raise HTTPException(status_code=422, detail="Cet établissement n'a pas encore de position GPS")

    # Lien officiel Google Maps : ouvre l'itinéraire dans l'application ou le navigateur
    google_maps_url = "https://www.google.com/maps/dir/?" + urlencode({
        "api": 1,
        "origin": f"{lat},{lon}",
        "destination": f"{row['latitude']},{row['longitude']}",
        "travelmode": mode,
    })

    return {
        "establishment_id": establishment_id,
        "name": row["establishment_name"],
        "commune": row["commune"],
        "destination": {"latitude": row["latitude"], "longitude": row["longitude"]},
        "mode": TRAVEL_MODES[mode],
        "straight_distance_km": round(distance_km(lat, lon, row["latitude"], row["longitude"]), 1),
        "position_confidence": row["geo_confidence"],
        "position_message": POSITION_MESSAGES.get(row["geo_confidence"], "Position inconnue."),
        "google_maps_url": google_maps_url,
    }