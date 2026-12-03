"""FastAPI entry point: seeds the database and runs the retention scheduler."""
import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import automation, models, seed
from .database import Base, SessionLocal, engine, ensure_columns
from .routers import admin, public

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "..", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    ensure_columns()
    db = SessionLocal()
    try:
        seed.seed(db)
        seed.ensure_restaurant_defaults(db)
    finally:
        db.close()

    stop = asyncio.Event()

    async def scheduler_loop():
        # Retention automation runs in the background every 30 minutes.
        while not stop.is_set():
            try:
                db = SessionLocal()
                try:
                    automation.process_due(db)
                finally:
                    db.close()
            except Exception:
                pass
            try:
                await asyncio.wait_for(stop.wait(), timeout=1800)
            except asyncio.TimeoutError:
                continue

    task = asyncio.create_task(scheduler_loop())
    yield
    stop.set()
    task.cancel()


app = FastAPI(
    title="Restaurant Automation System",
    description=(
        "QR opt-in rewards, AI chat menu, orders, feedback, loyalty, "
        "referrals and retention automation for restaurants."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(public.router)
app.include_router(admin.router)
app.include_router(admin.automation_router)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "restaurant-automation"}
