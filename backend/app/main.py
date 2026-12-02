from fastapi import FastAPI

from app.routers import establishments, reports, reviews, services, staff

# Création de l'application FastAPI
app = FastAPI(
    title="JORAAT CHIFAE API",
    description="API de la plateforme d'accès aux établissements de santé",
    version="1.0.0"
)

# Branchement des routes, famille par famille
app.include_router(services.router)
app.include_router(establishments.router)
app.include_router(reports.router)
app.include_router(reviews.router)
app.include_router(staff.router)


# Première route de test
@app.get("/")
def home():
    return {
        "message": "Bienvenue sur JORAAT CHIFAE !",
        "status": "API opérationnelle"
    }