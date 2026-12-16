import asyncio

from httpx import AsyncClient


async def _signup(client: AsyncClient, email: str, biz: str = "Studio Beta") -> dict[str, str]:
    res = await client.post(
        "/auth/signup",
        json={
            "business_name": biz,
            "full_name": "Owner",
            "email": email,
            "password": "password123",
        },
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


async def _setup_invoice_and_payment(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    phone: str | None = "9876543210",
) -> tuple[int, int]:
    c_res = await client.post(
        "/clients",
        json={"name": "Rohan Kapoor", "phone": phone},
        headers=headers,
    )
    cid = int(c_res.json()["id"])

    inv_res = await client.post(
        "/invoices",
        json={
            "client_id": cid,
            "issue_date": "2026-12-01",
            "tax_rate_bps": 1800,
            "items": [{"description": "Architecture Plan", "quantity": "1", "unit_price_paise": 100000}],
        },
        headers=headers,
    )
    inv_id = int(inv_res.json()["id"])

    pay_res = await client.post(
        f"/invoices/{inv_id}/payments",
        json={"amount_paise": 50000, "paid_on": "2026-12-05", "method": "upi", "reference": "UTR1"},
        headers=headers,
    )
    pay_id = int(pay_res.json()["id"])
    return inv_id, pay_id


async def test_pdf_endpoints_return_valid_pdf(client: AsyncClient) -> None:
    headers = await _signup(client, "pdf@example.com")
    inv_id, pay_id = await _setup_invoice_and_payment(client, headers)

    inv_pdf = await client.get(f"/invoices/{inv_id}/pdf", headers=headers)
    assert inv_pdf.status_code == 200
    assert inv_pdf.headers["content-type"] == "application/pdf"
    assert inv_pdf.content.startswith(b"%PDF")

    pay_pdf = await client.get(f"/payments/{pay_id}/pdf", headers=headers)
    assert pay_pdf.status_code == 200
    assert pay_pdf.headers["content-type"] == "application/pdf"
    assert pay_pdf.content.startswith(b"%PDF")


async def test_share_links_whatsapp_public_access_and_revoke(client: AsyncClient) -> None:
    headers = await _signup(client, "share@example.com", "Studio Beta")
    inv_id, pay_id = await _setup_invoice_and_payment(client, headers, phone="9876543210")

    # Invoice share with 10-digit Indian phone
    inv_share = await client.post(f"/invoices/{inv_id}/share", headers=headers)
    assert inv_share.status_code == 200
    inv_links = inv_share.json()
    assert inv_links["url"].startswith("http://localhost:8000/s/i/")
    assert inv_links["whatsapp_url"].startswith("https://wa.me/919876543210?text=")

    inv_token = inv_links["url"].rsplit("/", 1)[-1]
    public_inv = await client.get(f"/s/i/{inv_token}")
    assert public_inv.status_code == 200
    assert public_inv.headers["content-type"] == "application/pdf"
    assert "inline" in public_inv.headers["content-disposition"]
    assert public_inv.headers["cache-control"] == "private, no-store"
    assert public_inv.headers["x-robots-tag"] == "noindex, nofollow"
    assert public_inv.content.startswith(b"%PDF")

    # Revoke invoice share -> 404
    rev_inv = await client.delete(f"/invoices/{inv_id}/share", headers=headers)
    assert rev_inv.status_code == 204
    assert (await client.get(f"/s/i/{inv_token}")).status_code == 404

    # Payment share
    pay_share = await client.post(f"/payments/{pay_id}/share", headers=headers)
    assert pay_share.status_code == 200
    pay_token = pay_share.json()["url"].rsplit("/", 1)[-1]
    public_pay = await client.get(f"/s/r/{pay_token}")
    assert public_pay.status_code == 200
    assert public_pay.headers["cache-control"] == "private, no-store"
    assert public_pay.headers["x-robots-tag"] == "noindex, nofollow"
    assert public_pay.content.startswith(b"%PDF")

    assert (await client.delete(f"/payments/{pay_id}/share", headers=headers)).status_code == 204
    assert (await client.get(f"/s/r/{pay_token}")).status_code == 404


async def test_whatsapp_url_without_phone_and_void_invoice_share_404(client: AsyncClient) -> None:
    headers = await _signup(client, "nophone@example.com")
    inv_id, _ = await _setup_invoice_and_payment(client, headers, phone=None)

    share_res = await client.post(f"/invoices/{inv_id}/share", headers=headers)
    assert share_res.status_code == 200
    assert share_res.json()["whatsapp_url"].startswith("https://wa.me/?text=")

    # Unknown token -> 404
    assert (await client.get("/s/i/nonexistent-token")).status_code == 404

    # Void invoice cannot be shared or viewed publicly
    c_res = await client.post("/clients", json={"name": "Void Client"}, headers=headers)
    v_inv = (
        await client.post(
            "/invoices",
            json={
                "client_id": c_res.json()["id"],
                "issue_date": "2026-12-01",
                "items": [{"description": "X", "quantity": "1", "unit_price_paise": 100}],
            },
            headers=headers,
        )
    ).json()
    await client.post(f"/invoices/{v_inv['id']}/void", headers=headers)
    assert (await client.post(f"/invoices/{v_inv['id']}/share", headers=headers)).status_code == 409


async def test_pdf_and_share_tenant_isolation(client: AsyncClient) -> None:
    headers_a = await _signup(client, "sa@example.com", "A")
    headers_b = await _signup(client, "sb@example.com", "B")
    inv_b, pay_b = await _setup_invoice_and_payment(client, headers_b)

    assert (await client.get(f"/invoices/{inv_b}/pdf", headers=headers_a)).status_code == 404
    assert (await client.post(f"/invoices/{inv_b}/share", headers=headers_a)).status_code == 404
    assert (await client.delete(f"/invoices/{inv_b}/share", headers=headers_a)).status_code == 404

    assert (await client.get(f"/payments/{pay_b}/pdf", headers=headers_a)).status_code == 404
    assert (await client.post(f"/payments/{pay_b}/share", headers=headers_a)).status_code == 404
    assert (await client.delete(f"/payments/{pay_b}/share", headers=headers_a)).status_code == 404


async def test_pdf_request_and_health_run_concurrently(client: AsyncClient) -> None:
    headers = await _signup(client, "concurrent-pdf@example.com")
    inv_id, _ = await _setup_invoice_and_payment(client, headers)

    pdf_res, health_res = await asyncio.gather(
        client.get(f"/invoices/{inv_id}/pdf", headers=headers),
        client.get("/health"),
    )
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "ok"
