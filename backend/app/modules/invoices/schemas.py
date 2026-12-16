from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

InvoiceStatus = Literal["issued", "void"]
PaymentStatus = Literal["unpaid", "partially_paid", "paid"]


class InvoiceItemCreate(BaseModel):
    """Request payload for a single invoice line item."""

    description: str = Field(min_length=1, max_length=255)
    quantity: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    unit_price_paise: int = Field(ge=0)


class InvoiceItemRead(BaseModel):
    """Response representation of an invoice line item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    description: str
    quantity: Decimal
    unit_price_paise: int
    line_total_paise: int


class InvoiceCreate(BaseModel):
    """Request payload for creating an invoice."""

    client_id: int
    items: list[InvoiceItemCreate] = Field(min_length=1)
    tax_rate_bps: int = Field(default=0, ge=0, le=10000)
    issue_date: date
    due_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)


class InvoiceUpdate(BaseModel):
    """Request payload for updating an invoice that has no payments."""

    items: list[InvoiceItemCreate] | None = Field(default=None, min_length=1)
    tax_rate_bps: int | None = Field(default=None, ge=0, le=10000)
    issue_date: date | None = None
    due_date: date | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("items", "tax_rate_bps", "issue_date")
    @classmethod
    def required_fields_not_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Field cannot be null")
        return value


class InvoiceRead(BaseModel):
    """Summary representation of an invoice."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    client_id: int
    number: str
    issue_date: date
    due_date: date | None
    notes: str | None
    tax_rate_bps: int
    subtotal_paise: int
    tax_paise: int
    total_paise: int
    status: InvoiceStatus
    created_at: datetime
    updated_at: datetime


class InvoiceDetailRead(InvoiceRead):
    """Detailed representation of an invoice with items and payment status."""

    items: list[InvoiceItemRead]
    amount_paid_paise: int
    balance_paise: int
    payment_status: PaymentStatus
