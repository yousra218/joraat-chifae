"""
Avis des patients : une note de 1 à 5 et un commentaire.
"""
from fastapi import APIRouter

from app.database.connection import get_connection
from app.schemas.patient import ReviewCreate
from app.services.checks import check_establishment_and_service

router = APIRouter(prefix="/reviews", tags=["Avis"])


@router.post("", status_code=201)
def create_review(review: ReviewCreate):
    """Le patient laisse un avis. Il compte aussitôt dans la note moyenne de l'établissement."""
    connection = get_connection()
    try:
        check_establishment_and_service(connection, review.establishment_id, review.service_code)
        cursor = connection.execute("""
            INSERT INTO patient_reviews (establishment_id, service_code, rating_overall,
                                         rating_reception, rating_waiting, rating_cleanliness,
                                         rating_availability, comment, patient_ref)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (review.establishment_id, review.service_code, review.rating_overall,
              review.rating_reception, review.rating_waiting, review.rating_cleanliness,
              review.rating_availability, review.comment, review.patient_ref))
        connection.commit()
        review_id = cursor.lastrowid
    finally:
        connection.close()

    return {"review_id": review_id, "message": "Merci pour votre avis !"}