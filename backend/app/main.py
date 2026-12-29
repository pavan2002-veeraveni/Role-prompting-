from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth_routes import auth_router
from app.api.routes import router
from app.config import settings
from app.persistence.db import Base, SessionLocal, engine
from app.persistence.seed import seed_personas, seed_users


def init_database() -> None:
    """Ensure tables exist and default personas/demo accounts are seeded idempotently."""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_personas(db)
        if settings.seed_demo_users:
            seed_users(db)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_database()
    yield


app = FastAPI(title="RoleLab API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(router)
