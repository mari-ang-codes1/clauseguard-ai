from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
DatabaseSession = Annotated[Session, Depends(get_db)]


def unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], db: DatabaseSession
) -> User:
    try:
        user_id = int(decode_access_token(token))
        if not 0 < user_id <= 2_147_483_647:
            raise ValueError
    except (InvalidTokenError, ValueError):
        raise unauthorized("Invalid or expired access token.") from None
    user = db.get(User, user_id)
    if user is None:
        raise unauthorized("Invalid or expired access token.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
