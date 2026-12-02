"""
Sécurité du portail Staff : mots de passe et badges (jetons JWT).
"""
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings

ALGORITHM = "HS256"
PBKDF2_ITERATIONS = 600_000


# ---------- Mots de passe ----------

def hash_password(password: str) -> str:
    """Empreinte du mot de passe : pbkdf2_sha256$iterations$sel$empreinte (même format que le script 21)."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    """Recalcule l'empreinte avec le même sel et la compare à celle de la base."""
    if not stored:
        return False
    try:
        algorithm, iterations, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 bytes.fromhex(salt_hex), int(iterations))
    return hmac.compare_digest(digest.hex(), digest_hex)


# ---------- Badges (jetons) ----------

def create_access_token(staff_id: int, establishment_id: int, role: str) -> str:
    """Fabrique un badge signé qui dit qui est le staff et pour quel établissement."""
    expire = datetime.now(timezone.utc) + timedelta(hours=settings.token_expire_hours)
    payload = {"sub": str(staff_id), "establishment_id": establishment_id,
               "role": role, "exp": expire}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


bearer_scheme = HTTPBearer(description="Collez ici le badge (access_token) reçu à la connexion")


def get_current_staff(credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme)) -> dict:
    """À mettre sur chaque route Staff : vérifie le badge et renvoie qui est connecté."""
    try:
        payload = jwt.decode(credentials.credentials, settings.secret_key, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Badge expiré : reconnectez-vous")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Badge invalide")
    return {"staff_id": int(payload["sub"]),
            "establishment_id": payload["establishment_id"],
            "role": payload["role"]}