from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, DatabaseSession, unauthorized
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.schemas.auth import RegisterRequest, TokenResponse, UserResponse

router = APIRouter(prefix="/auth", tags=["auth"])
# A valid bcrypt hash with the same work factor as registered users.
DUMMY_PASSWORD_HASH = hash_password("unused-login-timing-password")


@router.post(
    "/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED
)
def register(payload: RegisterRequest, db: DatabaseSession) -> User:
    email = payload.email.casefold()
    user = User(
        email=email, hashed_password=hash_password(payload.password.get_secret_value())
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.scalar(select(User.id).where(User.email == email)) is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Email already registered."
            ) from None
        raise
    return user


@router.post("/login", response_model=TokenResponse)
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DatabaseSession
) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == form.username.strip().casefold()))
    password_hash = user.hashed_password if user else DUMMY_PASSWORD_HASH
    if (
        "\x00" in form.password
        or not verify_password(form.password, password_hash)
        or user is None
    ):
        raise unauthorized("Invalid email or password.")
    return TokenResponse(access_token=create_access_token(user.id))


@router.get("/me", response_model=UserResponse)
def me(user: CurrentUser) -> User:
    return user
