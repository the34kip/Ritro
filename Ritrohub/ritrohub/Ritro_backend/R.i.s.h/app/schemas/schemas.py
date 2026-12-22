"""Request models shared by the kept routes.

R1-lite keeps only the account, admin-user, comment and support-ticket shapes; the
project/release/report/comment-moderation schemas went with the creator system.
"""
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field


class RegisterIn(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    display_name: str = Field(default="", max_length=20)
    password: str = Field(min_length=10, max_length=128)


class LoginIn(BaseModel):
    # Backwards-compatible field name; accepts either Ritro username or verified email.
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class SetPasswordIn(BaseModel):
    password: str = Field(min_length=10, max_length=128)


class UserAdminIn(BaseModel):
    # member | content_admin | admin | owner. Only an owner may change this, and owner
    # itself only through the configured GitHub identity, never here.
    role: Optional[Literal["member", "content_admin", "admin", "owner"]] = None
    is_active: Optional[bool] = None
    # Kept so an old panel payload does not 422; it grants nothing since publishing is staff-only.
    is_trusted: Optional[bool] = None


class UserOut(BaseModel):
    id: int
    email: Optional[EmailStr] = None
    username: str
    display_name: str
    role: str
    created_at: str


class CommentIn(BaseModel):
    body: str = Field(min_length=2, max_length=3000)


class SupportTicketIn(BaseModel):
    name: str = Field(default="", max_length=80)
    email: EmailStr | None = None
    topic: str = Field(default="general", pattern=r"^(general|account|download|copyright|security|suggestion)$")
    subject: str = Field(min_length=3, max_length=120)
    message: str = Field(min_length=10, max_length=5000)


class SupportStatusIn(BaseModel):
    status: str = Field(pattern=r"^(open|reviewing|resolved|closed)$")
