"""
Forme des données envoyées par le staff.
"""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class LoginRequest(BaseModel):
    email: str = Field(..., max_length=200)
    password: str = Field(..., max_length=200)


class ServiceStatusCreate(BaseModel):
    """Déclaration d'un état de service par le staff (panne, perturbation, retour à la normale)."""
    service_code: str
    status: Literal["indisponible", "perturbe", "disponible"]
    reason: str | None = Field(None, max_length=300, description="ex. Appareil en panne")
    start_at: date = Field(..., description="Date de début, format AAAA-MM-JJ (peut être future)")
    end_at: date | None = Field(None, description="Date de fin prévue, vide si inconnue")

    @model_validator(mode="after")
    def end_after_start(self):
        if self.end_at and self.end_at < self.start_at:
            raise ValueError("La date de fin doit être après la date de début")
        return self


class ReportUpdate(BaseModel):
    """Le staff fait avancer une réclamation."""
    status: Literal["en_cours", "resolue", "cloturee"]
    resolution_note: str | None = Field(None, max_length=1000)

    @model_validator(mode="after")
    def note_required_to_close(self):
        if self.status in ("resolue", "cloturee") and not self.resolution_note:
            raise ValueError("Expliquez la solution (resolution_note) pour résoudre ou clôturer")
        return self