
from fastapi import FastAPI

# Création de l'application FastAPI
app = FastAPI(
    title="JORAAT CHIFAE API",
    description="API de la plateforme d'accès aux établissements de santé",
    version="1.0.0"
)

# Première route de test
@app.get("/")
def home():
    return {
        "message": "Bienvenue sur JORAAT CHIFAE !",
        "status": "API opérationnelle"
    }
