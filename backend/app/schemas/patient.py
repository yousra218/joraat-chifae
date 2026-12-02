"""
Forme des données que le patient envoie (réclamations et avis).
FastAPI vérifie automatiquement ces règles et refuse les données incorrectes (erreur 422).
"""
from typing import Literal

from pydantic import BaseModel, Field

# Types de réclamation autorisés (les mêmes que dans schema.sql)
ReportType = Literal[
    "service_absent",          # le service n'existe pas dans cet établissement
    "service_indisponible",    # le service existe mais ne fonctionnait pas
    "equipement_en_panne",
    "accueil",
    "attente",
    "accessibilite",
    "emplacement_incorrect",   # la position sur la carte est fausse
    "autre",
]


class ReportCreate(BaseModel):
    """Réclamation envoyée par un patient."""
    establishment_id: int
    service_code: str | None = Field(None, description="Vide si la réclamation ne vise pas un service")
    report_type: ReportType
    description: str | None = Field(None, max_length=1000)
    patient_ref: str | None = Field(None, max_length=64, description="Identifiant du patient dans l'app")


class ReviewCreate(BaseModel):
    """Avis (note et commentaire) laissé par un patient."""
    establishment_id: int
    service_code: str | None = None
    rating_overall: int = Field(..., ge=1, le=5, description="Note générale de 1 à 5")
    rating_reception: int | None = Field(None, ge=1, le=5, description="Accueil")
    rating_waiting: int | None = Field(None, ge=1, le=5, description="Attente")
    rating_cleanliness: int | None = Field(None, ge=1, le=5, description="Propreté")
    rating_availability: int | None = Field(None, ge=1, le=5, description="Disponibilité du service")
    comment: str | None = Field(None, max_length=1000)
    patient_ref: str | None = Field(None, max_length=64)