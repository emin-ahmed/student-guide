from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, chat, orientation
from app.config import settings

app = FastAPI(title="student-guide")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(chat.router, prefix="/api")
app.include_router(orientation.router, prefix="/api")
app.include_router(admin.router, prefix="/api/admin")


@app.get("/api/health")
def health():
    return {"ok": True}
