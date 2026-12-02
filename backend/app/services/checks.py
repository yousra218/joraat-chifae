"""
Vérifications communes avant d'écrire dans la base.
"""
import sqlite3

from fastapi import HTTPException


def check_establishment_and_service(connection: sqlite3.Connection,
                                    establishment_id: int, service_code: str | None) -> None:
    """Refuse un établissement inconnu, ou un service qu'il n'offre pas."""
    if not connection.execute("SELECT 1 FROM health_establishments WHERE establishment_id = ?",
                              (establishment_id,)).fetchone():
        raise HTTPException(status_code=404, detail=f"Établissement inconnu : {establishment_id}")
    if service_code is None:
        return
    if not connection.execute("SELECT 1 FROM services WHERE service_code = ?",
                              (service_code,)).fetchone():
        raise HTTPException(status_code=404, detail=f"Service inconnu : {service_code}")