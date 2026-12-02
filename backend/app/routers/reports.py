"""
Réclamations des patients : en déposer une, puis suivre son traitement.
"""
from fastapi import APIRouter, HTTPException

from app.database.connection import get_connection
from app.schemas.patient import ReportCreate
from app.services.checks import check_establishment_and_service

router = APIRouter(prefix="/reports", tags=["Réclamations"])


@router.post("", status_code=201)
def create_report(report: ReportCreate):
    """Le patient dépose une réclamation. Elle arrive au staff avec le statut « recue »."""
    connection = get_connection()
    try:
        check_establishment_and_service(connection, report.establishment_id, report.service_code)
        cursor = connection.execute("""
            INSERT INTO patient_reports (establishment_id, service_code, report_type,
                                         description, patient_ref)
            VALUES (?, ?, ?, ?, ?)
        """, (report.establishment_id, report.service_code, report.report_type,
              report.description, report.patient_ref))
        connection.commit()
        report_id = cursor.lastrowid
    finally:
        connection.close()

    return {"report_id": report_id, "status": "recue",
            "message": "Votre réclamation a bien été reçue. Merci !"}


@router.get("/{report_id}")
def get_report(report_id: int):
    """Le patient suit sa réclamation : reçue, en cours, résolue ou clôturée."""
    connection = get_connection()
    try:
        row = connection.execute("""
            SELECT r.report_id, r.establishment_id, he.establishment_name, r.service_code,
                   r.report_type, r.description, r.status, r.resolution_note,
                   r.created_at, r.updated_at
            FROM patient_reports r
            JOIN health_establishments he ON he.establishment_id = r.establishment_id
            WHERE r.report_id = ?
        """, (report_id,)).fetchone()
    finally:
        connection.close()

    if not row:
        raise HTTPException(status_code=404, detail=f"Réclamation inconnue : {report_id}")
    return dict(row)