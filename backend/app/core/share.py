from urllib.parse import quote

from pydantic import BaseModel

from app.core.money import format_inr_paise


class ShareLinkRead(BaseModel):
    """Response payload containing public share and WhatsApp links."""

    url: str
    whatsapp_url: str


def format_whatsapp_phone(phone: str | None) -> str:
    """Extract digits from a client phone, prefixing 91 for 10-digit Indian numbers."""
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if len(digits) == 10:
        return f"91{digits}"
    return digits


def build_share_links(
    *,
    public_base_url: str,
    path_prefix: str,
    token: str,
    client_phone: str | None,
    business_name: str,
    doc_label: str,
    doc_number: str,
    amount_paise: int,
) -> ShareLinkRead:
    """Build the public share URL and pre-filled WhatsApp click-to-chat URL."""
    base = public_base_url.rstrip("/")
    url = f"{base}{path_prefix}/{token}"
    message = (
        f"Hi, here is your {doc_label} {doc_number} for {format_inr_paise(amount_paise)} "
        f"from {business_name}: {url}"
    )
    encoded_text = quote(message)
    wa_phone = format_whatsapp_phone(client_phone)
    whatsapp_url = (
        f"https://wa.me/{wa_phone}?text={encoded_text}"
        if wa_phone
        else f"https://wa.me/?text={encoded_text}"
    )
    return ShareLinkRead(url=url, whatsapp_url=whatsapp_url)
