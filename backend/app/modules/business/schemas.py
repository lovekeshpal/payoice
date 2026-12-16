import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

_GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_UPI_RE = re.compile(r"^[^@\s]+@[^@\s]+$")


class BusinessRead(BaseModel):
    """Public representation of the authenticated user's business profile."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str | None
    phone: str | None
    email: EmailStr | None
    gstin: str | None
    upi_id: str | None
    created_at: datetime


class BusinessUpdate(BaseModel):
    """Request payload for updating the business profile (owner only)."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    address: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=20)
    email: EmailStr | None = None
    gstin: str | None = None
    upi_id: str | None = Field(default=None, max_length=100)

    @field_validator("name")
    @classmethod
    def name_must_not_be_null(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("name cannot be null")
        return value

    @field_validator("gstin")
    @classmethod
    def validate_gstin(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if not _GSTIN_RE.match(normalized):
            raise ValueError("Invalid 15-character Indian GSTIN format")
        return normalized

    @field_validator("upi_id")
    @classmethod
    def validate_upi_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not _UPI_RE.match(normalized):
            raise ValueError("Invalid UPI ID format (expected name@bank)")
        return normalized
