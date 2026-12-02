"""
Portail Staff : connexion, puis actions limitées à SON établissement.
"""
from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import create_access_token, get_current_staff, verify_password
from app.database.connection import get_connection
from app.schemas.staff import LoginRequest, ReportUpdate, ServiceStatusCreate

router = APIRouter(prefix="/staff", tags=["Staff"])


# ==================================================
# CONNEXION
# ==================================================

@router.post("/login")
def login(credentials: LoginRequest):
    """Le staff donne son email et son mot de passe et reçoit un badge valable quelques heures."""
    connection = get_connection()
    try:
        staff = connection.execute("""
            SELECT sa.staff_id, sa.establishment_id, sa.full_name, sa.role, sa.password_hash,
                   sa.is_active, he.establishment_name
            FROM staff_accounts sa
            JOIN health_establishments he ON he.establishment_id = sa.establishment_id
            WHERE sa.email = ?
        """, (credentials.email.strip().lower(),)).fetchone()
    finally:
        connection.close()

    # Même message que l'email ou le mot de passe soit faux : on ne dit pas lequel
    if not staff or not verify_password(credentials.password, staff["password_hash"]):
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect")
    if not staff["is_active"]:
        raise HTTPException(status_code=403, detail="Compte désactivé")

    token = create_access_token(staff["staff_id"], staff["establishment_id"], staff["role"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "staff": {"staff_id": staff["staff_id"], "full_name": staff["full_name"],
                  "role": staff["role"], "establishment_id": staff["establishment_id"],
                  "establishment_name": staff["establishment_name"]},
    }


@router.get("/me")
def who_am_i(current: dict = Depends(get_current_staff)):
    """Qui suis-je ? Sert à vérifier que le badge fonctionne."""
    return current


# ==================================================
# DÉCLARER L'ÉTAT D'UN SERVICE (panne, perturbation, retour à la normale)
# ==================================================

@router.post("/service-status", status_code=201)
def declare_service_status(declaration: ServiceStatusCreate,
                           current: dict = Depends(get_current_staff)):
    """Le staff déclare l'état d'un service de SON établissement (jamais d'un autre)."""
    establishment_id = current["establishment_id"]
    connection = get_connection()
    try:
        offered = connection.execute("""
            SELECT 1 FROM v_establishment_services WHERE establishment_id = ? AND service_code = ?
        """, (establishment_id, declaration.service_code)).fetchone()
        if not offered:
            raise HTTPException(status_code=422,
                                detail=f"Votre établissement n'offre pas le service {declaration.service_code}")
        cursor = connection.execute("""
            INSERT INTO service_status (establishment_id, service_code, status, reason,
                                        start_at, end_at, declared_by)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (establishment_id, declaration.service_code, declaration.status, declaration.reason,
              declaration.start_at.isoformat(),
              declaration.end_at.isoformat() if declaration.end_at else None,
              current["staff_id"]))
        connection.commit()
        status_id = cursor.lastrowid
    finally:
        connection.close()

    return {"status_id": status_id, "message": "Déclaration enregistrée : les patients sont prévenus."}


@router.get("/service-status")
def list_service_status(current: dict = Depends(get_current_staff)):
    """Les déclarations en cours ou à venir de SON établissement."""
    connection = get_connection()
    try:
        rows = connection.execute("""
            SELECT st.status_id, st.service_code, s.service_name, st.status, st.reason,
                   st.start_at, st.end_at, sa.full_name AS declared_by, st.declared_at
            FROM service_status st
            JOIN services s ON s.service_code = st.service_code
            JOIN staff_accounts sa ON sa.staff_id = st.declared_by
            WHERE st.establishment_id = ? AND (st.end_at IS NULL OR st.end_at >= date('now'))
            ORDER BY st.start_at
        """, (current["establishment_id"],)).fetchall()
    finally:
        connection.close()
    return [dict(r) for r in rows]


# ==================================================
# TRAITER LES RÉCLAMATIONS DE SON ÉTABLISSEMENT
# ==================================================

@router.get("/reports")
def list_reports(status: str | None = Query(None, description="recue, en_cours, resolue ou cloturee"),
                 current: dict = Depends(get_current_staff)):
    """Les réclamations reçues par SON établissement, les plus récentes d'abord."""
    connection = get_connection()
    try:
        sql = """
            SELECT r.report_id, r.service_code, r.report_type, r.description, r.status,
                   r.resolution_note, r.created_at, r.updated_at
            FROM patient_reports r
            WHERE r.establishment_id = ?
        """
        params = [current["establishment_id"]]
        if status:
            sql += " AND r.status = ?"
            params.append(status)
        rows = connection.execute(sql + " ORDER BY r.created_at DESC", params).fetchall()
    finally:
        connection.close()
    return [dict(r) for r in rows]


@router.patch("/reports/{report_id}")
def update_report(report_id: int, update: ReportUpdate,
                  current: dict = Depends(get_current_staff)):
    """Le staff fait avancer une réclamation de SON établissement : en cours, résolue, clôturée."""
    connection = get_connection()
    try:
        report = connection.execute(
            "SELECT establishment_id FROM patient_reports WHERE report_id = ?", (report_id,)).fetchone()
        if not report:
            raise HTTPException(status_code=404, detail=f"Réclamation inconnue : {report_id}")
        if report["establishment_id"] != current["establishment_id"]:
            raise HTTPException(status_code=403, detail="Cette réclamation concerne un autre établissement")
        connection.execute("""
            UPDATE patient_reports
            SET status = ?, resolution_note = ?, handled_by = ?, updated_at = datetime('now', 'localtime')
            WHERE report_id = ?
        """, (update.status, update.resolution_note, current["staff_id"], report_id))
        connection.commit()
    finally:
        connection.close()

    return {"report_id": report_id, "status": update.status, "message": "Réclamation mise à jour."}