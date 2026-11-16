from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_admin
from ..models import User
from ..schemas import (
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)
from ..security import create_access_token, hash_password, verify_password
from ..services.audit import log_action
from ..services.serializers import user_out

router = APIRouter(prefix="/auth", tags=["Autenticación"])


@router.post("/login", response_model=TokenResponse, summary="Iniciar sesión")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if user is None or not user.is_active or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos",
        )
    log_action(db, user.id, "login", "user", user.id)
    db.commit()
    token = create_access_token(user.email, user.role)
    return TokenResponse(access_token=token, user=user_out(user))


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED, summary="Registrar usuario")
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> UserOut:
    email = payload.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ya existe un usuario con ese correo")
    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        hashed_password=hash_password(payload.password),
        role="analyst",
        is_active=True,
    )
    db.add(user)
    db.flush()
    log_action(db, user.id, "register", "user", user.id)
    db.commit()
    db.refresh(user)
    return user_out(user)


@router.get("/me", response_model=UserOut, summary="Usuario autenticado")
def me(current_user: User = Depends(get_current_user)) -> UserOut:
    return user_out(current_user)


@router.post("/change-password", summary="Cambiar contraseña")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La contraseña actual no es correcta")
    current_user.hashed_password = hash_password(payload.new_password)
    log_action(db, current_user.id, "change_password", "user", current_user.id)
    db.commit()
    return {"message": "Contraseña actualizada correctamente"}


@router.get("/users", response_model=list[UserOut], summary="Listar usuarios (admin)")
def list_users(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    users = db.query(User).order_by(User.id).all()
    return [user_out(user) for user in users]
