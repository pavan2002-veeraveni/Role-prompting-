import uuid

from sqlalchemy.orm import Session

from app.config import settings
from app.persistence.db import Base, SessionLocal, engine
from app.persistence.models import Persona, User
from app.security import hash_password

# Fixed namespace so seeded personas/users share identical IDs across serverless instances.
ROLELAB_SEED_NAMESPACE = uuid.UUID("7f3b9c12-4a8e-4d61-9b52-8e1f2a3c4d5e")


def deterministic_id(kind: str, key: str) -> str:
    return str(uuid.uuid5(ROLELAB_SEED_NAMESPACE, f"{kind}:{key}"))


DEFAULT_PERSONAS = [
    {
        "key": "teacher",
        "display_name": "Teacher",
        "objective": "Explain concepts simply so a newcomer can understand and apply them.",
        "tone": "Clear, warm, structured, plain-language",
        "hard_constraints": [
            "Define necessary technical terms.",
            "Include exactly one concrete analogy.",
            "Avoid unsupported claims.",
        ],
    },
    {
        "key": "auditor",
        "display_name": "Auditor",
        "objective": "Assess risk first, identify required controls, and separate facts from assumptions.",
        "tone": "Concise, skeptical, risk-first",
        "hard_constraints": [
            "Name the control or evidence needed.",
            "Distinguish verified facts from assumptions.",
            "Do not invent citations or unqualified conclusions.",
        ],
    },
    {
        "key": "planner",
        "display_name": "Planner",
        "objective": "Produce an ordered execution plan with owners, effort estimates, and acceptance evidence.",
        "tone": "Action-oriented, structured, pragmatic",
        "hard_constraints": [
            "List owner role, effort estimate, and dependencies.",
            "Label all effort estimates explicitly as estimates.",
            "Specify concrete acceptance evidence per step.",
        ],
    },
]

DEFAULT_USERS = [
    {
        "username": "admin",
        "email": "admin@rolelab.local",
        "display_name": "Platform Admin",
        "role": "admin",
        "password": "Admin@12345",
    },
    {
        "username": "teacher",
        "email": "teacher@rolelab.local",
        "display_name": "Demo Teacher",
        "role": "teacher",
        "password": "Teacher@12345",
    },
    {
        "username": "auditor",
        "email": "auditor@rolelab.local",
        "display_name": "Demo Auditor",
        "role": "auditor",
        "password": "Auditor@12345",
    },
    {
        "username": "planner",
        "email": "planner@rolelab.local",
        "display_name": "Demo Planner",
        "role": "planner",
        "password": "Planner@12345",
    },
]


def seed_personas(db: Session) -> None:
    for item in DEFAULT_PERSONAS:
        existing = db.query(Persona).filter(Persona.key == item["key"]).first()
        if not existing:
            db.add(Persona(id=deterministic_id("persona", item["key"]), **item, version=1, enabled=True))
    db.commit()


def seed_users(db: Session) -> None:
    for item in DEFAULT_USERS:
        existing = db.query(User).filter(User.username == item["username"]).first()
        if not existing:
            db.add(
                User(
                    id=deterministic_id("user", item["username"]),
                    username=item["username"],
                    email=item["email"],
                    display_name=item["display_name"],
                    role=item["role"],
                    password_hash=hash_password(item["password"]),
                    enabled=True,
                )
            )
    db.commit()


if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        seed_personas(session)
        if settings.seed_demo_users:
            seed_users(session)
    print("Seeded default personas and RBAC users idempotently.")
