from datetime import date
from typing import Literal

from pydantic import BaseModel

LedgerEntryKind = Literal["invoice", "payment"]


class LedgerEntryRead(BaseModel):
    """Single chronological debit or credit entry in a client's ledger."""

    kind: LedgerEntryKind
    entry_id: int
    date: date
    reference: str
    debit_paise: int
    credit_paise: int
    running_balance_paise: int


class ClientLedgerRead(BaseModel):
    """Client ledger with chronological entries and aggregate totals."""

    client_id: int
    client_name: str
    billed_paise: int
    paid_paise: int
    outstanding_paise: int
    entries: list[LedgerEntryRead]


class TopClientBalanceRead(BaseModel):
    """Outstanding balance summary for a single client."""

    client_id: int
    client_name: str
    billed_paise: int
    paid_paise: int
    outstanding_paise: int


class BusinessSummaryRead(BaseModel):
    """Business-wide receivables and collections summary."""

    total_outstanding_paise: int
    collected_this_month_paise: int
    clients_with_balance_count: int
    top_clients: list[TopClientBalanceRead]
