"""
Routes liées aux établissements : trouver ceux qui offrent un service.
"""
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from app.database.connection import get_connection
from app.services.geo import distance_km
from app.services.opening_hours import is_open

router = APIRouter(prefix="/establishments", tags=["Établissements"])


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