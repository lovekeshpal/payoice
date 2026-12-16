from httpx import AsyncClient


async def _signup(client: AsyncClient, email: str, biz: str = "Pay Biz") -> dict[str, str]:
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


async def _create_client_and_invoice(
    client: AsyncClient,
    headers: dict[str, str],
    total_paise: int = 1000,
) -> tuple[int, int]:
    c_res = await client.post("/clients", json={"name": "Client"}, headers=headers)
    cid = int(c_res.json()["id"])
    i_res = await client.post(
        "/invoices",
        json={
            "client_id": cid,
            "issue_date": "2026-12-01",
            "items": [{"description": "Work", "quantity": "1", "unit_price_paise": total_paise}],
        },
        headers=headers,
    )
    assert i_res.status_code == 201
    return cid, int(i_res.json()["id"])


async def test_payments_require_auth(client: AsyncClient) -> None:
    assert (
        await client.post(
            "/invoices/1/payments",
            json={"amount_paise": 100, "paid_on": "2026-12-01", "method": "cash"},
        )
    ).status_code == 401
    assert (await client.get("/payments")).status_code == 401
    assert (await client.get("/payments/1")).status_code == 401
    assert (await client.delete("/payments/1")).status_code == 401


async def test_payment_status_transitions_and_overpayment_422(client: AsyncClient) -> None:
    headers = await _signup(client, "pay1@example.com")
    _, inv_id = await _create_client_and_invoice(client, headers, total_paise=1000)

    # Initial: unpaid
    detail0 = (await client.get(f"/invoices/{inv_id}", headers=headers)).json()
    assert detail0["payment_status"] == "unpaid"
    assert detail0["amount_paid_paise"] == 0
    assert detail0["balance_paise"] == 1000

    # Partial payment -> partially_paid
    p1 = await client.post(
        f"/invoices/{inv_id}/payments",
        json={"amount_paise": 400, "paid_on": "2026-12-05", "method": "upi", "reference": "UTR1"},
        headers=headers,
    )
    assert p1.status_code == 201
    assert p1.json()["receipt_number"] == "RCPT-0001"

    detail1 = (await client.get(f"/invoices/{inv_id}", headers=headers)).json()
    assert detail1["payment_status"] == "partially_paid"
    assert detail1["amount_paid_paise"] == 400
    assert detail1["balance_paise"] == 600

    # Overpayment (700 > 600) -> 422
    over = await client.post(
        f"/invoices/{inv_id}/payments",
        json={"amount_paise": 700, "paid_on": "2026-12-06", "method": "cash"},
        headers=headers,
    )
    assert over.status_code == 422

    # Exact remaining payment -> paid
    p2 = await client.post(
        f"/invoices/{inv_id}/payments",
        json={"amount_paise": 600, "paid_on": "2026-12-07", "method": "bank_transfer"},
        headers=headers,
    )
    assert p2.status_code == 201
    assert p2.json()["receipt_number"] == "RCPT-0002"

    detail2 = (await client.get(f"/invoices/{inv_id}", headers=headers)).json()
    assert detail2["payment_status"] == "paid"
    assert detail2["amount_paid_paise"] == 1000
    assert detail2["balance_paise"] == 0

    # Delete p2 -> back to partially_paid
    del_res = await client.delete(f"/payments/{p2.json()['id']}", headers=headers)
    assert del_res.status_code == 204
    detail3 = (await client.get(f"/invoices/{inv_id}", headers=headers)).json()
    assert detail3["payment_status"] == "partially_paid"
    assert detail3["balance_paise"] == 600


async def test_payment_on_void_invoice_returns_422(client: AsyncClient) -> None:
    headers = await _signup(client, "voidpay@example.com")
    _, inv_id = await _create_client_and_invoice(client, headers, total_paise=500)

    void_res = await client.post(f"/invoices/{inv_id}/void", headers=headers)
    assert void_res.status_code == 200
    assert void_res.json()["status"] == "void"

    pay_res = await client.post(
        f"/invoices/{inv_id}/payments",
        json={"amount_paise": 100, "paid_on": "2026-12-08", "method": "cheque"},
        headers=headers,
    )
    assert pay_res.status_code == 422


async def test_payment_tenant_isolation(client: AsyncClient) -> None:
    headers_a = await _signup(client, "paya@example.com", "A")
    headers_b = await _signup(client, "payb@example.com", "B")
    _, inv_b = await _create_client_and_invoice(client, headers_b, total_paise=500)

    p_b = (
        await client.post(
            f"/invoices/{inv_b}/payments",
            json={"amount_paise": 200, "paid_on": "2026-12-08", "method": "cash"},
            headers=headers_b,
        )
    ).json()

    assert (
        await client.post(
            f"/invoices/{inv_b}/payments",
            json={"amount_paise": 100, "paid_on": "2026-12-08", "method": "cash"},
            headers=headers_a,
        )
    ).status_code == 404
    assert (await client.get("/payments", headers=headers_a)).json() == []
    assert (await client.get(f"/payments/{p_b['id']}", headers=headers_a)).status_code == 404
    assert (await client.delete(f"/payments/{p_b['id']}", headers=headers_a)).status_code == 404
