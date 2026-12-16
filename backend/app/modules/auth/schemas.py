from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class SignupRequest(BaseModel):
    """Request payload for creating a business and its owner user."""

    business_name: str = Field(min_length=1, max_length=120)
    full_name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class TokenResponse(BaseModel):
    """Access token response returned on signup, login, and refresh."""

    access_token: str
    token_type: str = "bearer"


class UserRead(BaseModel):
    """Public representation of an authenticated user."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    email: EmailStr
    full_name: str
    role: str
    created_at: datetime
