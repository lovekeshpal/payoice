from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PaymentMethod = Literal["cash", "upi", "bank_transfer", "cheque"]


class PaymentCreate(BaseModel):
    """Request payload for recording a payment against an invoice."""

    amount_paise: int = Field(gt=0)
    paid_on: date
    method: PaymentMethod
    reference: str | None = Field(default=None, max_length=120)


class PaymentRead(BaseModel):
    """Response representation of a recorded payment (receipt)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    client_id: int
    invoice_id: int
    receipt_number: str
    amount_paise: int
    paid_on: date
    method: PaymentMethod
    reference: str | None
    created_at: datetime
