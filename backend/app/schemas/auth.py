from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, SecretStr, field_validator


class RegisterRequest(BaseModel):
    email: EmailStr
    password: SecretStr

    @field_validator("password")
    @classmethod
    def validate_password(cls, password: SecretStr) -> SecretStr:
        value = password.get_secret_value()
        if not 8 <= len(value.encode("utf-8")) <= 72 or "\x00" in value:
            raise ValueError("Password must be 8 to 72 UTF-8 bytes with no null bytes.")
        return password


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
