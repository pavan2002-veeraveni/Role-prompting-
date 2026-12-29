"""Authentication and Admin user-management routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.domain.schemas import (
    AuthUserProfile,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserCreateRequest,
    UserOut,
    UserUpdateRequest,
)
from app.persistence.db import get_db
from app.persistence.models import User
from app.security import (
    create_access_token,
    get_role_modules,
    get_role_permissions,
    hash_password,
    verify_password,
)

auth_router = APIRouter(prefix="/api/v1")


def _to_profile(user: User) -> AuthUserProfile:
    return AuthUserProfile(
        id=user.id,
        username=user.username,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        enabled=user.enabled,
        created_at=user.created_at,
        updated_at=user.updated_at,
        allowed_modules=get_role_modules(user.role),
        permissions=get_role_permissions(user.role),
    )


@auth_router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    identifier = payload.username.strip().lower()
    user = (
        db.query(User)
        .filter(or_(User.username == identifier, User.email == identifier))
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled. Contact an administrator.",
        )

    token, expires_in = create_access_token(user.id, user.username, user.role)
    return TokenResponse(access_token=token, expires_in=expires_in, user=_to_profile(user))


@auth_router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    username = payload.username.strip().lower()
    email = payload.email.strip().lower()
    existing = db.query(User).filter(or_(User.username == username, User.email == email)).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username or email already exists.")

    user = User(
        username=username,
        email=email,
        display_name=payload.display_name.strip(),
        role=payload.role,
        password_hash=hash_password(payload.password),
        enabled=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token, expires_in = create_access_token(user.id, user.username, user.role)
    return TokenResponse(access_token=token, expires_in=expires_in, user=_to_profile(user))


@auth_router.get("/auth/me", response_model=AuthUserProfile)
def me(current_user: User = Depends(get_current_user)):
    return _to_profile(current_user)


@auth_router.post("/auth/logout")
def logout(current_user: User = Depends(get_current_user)):
    return {"status": "ok", "username": current_user.username}


@auth_router.get("/users", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("users:manage")),
):
    return db.query(User).order_by(User.role, User.username).all()


@auth_router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("users:manage")),
):
    username = payload.username.strip().lower()
    email = payload.email.strip().lower()
    existing = db.query(User).filter(or_(User.username == username, User.email == email)).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username or email already exists.")
    user = User(
        username=username,
        email=email,
        display_name=payload.display_name.strip(),
        role=payload.role,
        password_hash=hash_password(payload.password),
        enabled=payload.enabled,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@auth_router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: str,
    payload: UserUpdateRequest,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_permission("users:manage")),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    updates = payload.model_dump(exclude_unset=True)
    if user.id == admin_user.id:
        if updates.get("enabled") is False:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot disable your own admin account.")
        if updates.get("role") is not None and updates["role"] != "admin":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot demote your own admin account.")

    if "password" in updates and updates["password"]:
        user.password_hash = hash_password(updates.pop("password"))
    else:
        updates.pop("password", None)

    for key, value in updates.items():
        setattr(user, key, value)
    db.commit()
    db.refresh(user)
    return user
