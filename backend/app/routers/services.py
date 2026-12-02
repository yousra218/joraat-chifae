"""
Routes liées au catalogue des services (vaccination, accouchement...).
"""
from fastapi import APIRouter

from app.database.connection import get_connection

router = APIRouter(prefix="/services", tags=["Services"])


# Liste des services que le patient peut choisir
@router.get("")
def list_services():
    connection = get_connection()
    try:
        rows = connection.execute("""
            SELECT s.service_code,
                   s.service_name,
                   s.domain,
                   s.description,
                   COUNT(DISTINCT v.establishment_id) AS establishments_count
            FROM services s
            LEFT JOIN v_establishment_services v ON v.service_code = s.service_code
            GROUP BY s.service_code
            ORDER BY s.domain, s.service_name
        """).fetchall()
    finally:
        connection.close()

    return [dict(row) for row in rows]