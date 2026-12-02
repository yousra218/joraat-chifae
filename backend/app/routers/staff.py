"""
Portail Staff : connexion, puis actions limitées à SON établissement.
"""
from fastapi import APIRouter, Depends, HTTPException

from app.core.security import create_access_token, get_current_staff, verify_password
from app.database.connection import get_connection
from app.schemas.staff import LoginRequest

router = APIRouter(prefix="/staff", tags=["Staff"])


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