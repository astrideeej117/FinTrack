"""FinTrack application entry point and router registration."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.auth import install_auth
from backend.routers import budgets, categories, savings, transactions
from backend.routers.exports import router as exports_router


app = FastAPI(
    title= "FinTrack API",
    description= "API for tracking financial transactions and generating reports.",
    version= "0.1.0",
)


@app.get("/api/health")

def health_check():
    return {"status": "healthy",
            "message": "FinTrack API is running smoothly."}


# Register all API endpoints before the catch-all static mount.
app.include_router(categories.router)
app.include_router(transactions.router)
app.include_router(budgets.router)
app.include_router(savings.router)
app.include_router(exports_router)
install_auth(app)

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR.parent / "frontend"

app.mount(
    "/",
    StaticFiles(directory=str(FRONTEND_DIR), html=True),
    name="frontend",
)
