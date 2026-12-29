from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import RoleEnum


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: RoleEnum
    phone: str | None = Field(default=None, max_length=32)
    institution_id: str | None = None  # a college head picks their college from the registry
    university_id: str | None = None  # kept for older clients; same meaning as institution_id
    department: str | None = None
    roll_number: str | None = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: EmailStr
    role: RoleEnum
    phone: str | None = None
    is_email_verified: bool = False
    must_change_password: bool = False
    is_reviewer: bool = False


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=32)


class PasswordReset(BaseModel):
    email: EmailStr
    code: str
    new_password: str = Field(min_length=8, max_length=128)

class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)
