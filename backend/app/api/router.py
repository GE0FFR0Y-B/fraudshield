from fastapi import APIRouter

from app.api import admin, alerts, auth, imports, transactions, users

api_router = APIRouter(prefix="/api/v1")
for r in (auth.router, users.router, imports.router, transactions.router, alerts.router, admin.router):
    api_router.include_router(r)
