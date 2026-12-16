from datetime import UTC, datetime

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.ledger.service import get_business_summary


async def _signup(client: AsyncClient, email: str, biz: str = "Ledger Biz") -> dict[str, str]:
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


async def test_ledger_and_summary_require_auth(client: AsyncClient) -> None:
    assert (await client.get("/clients/1/ledger")).status_code == 401
    assert (await client.get("/summary")).status_code == 401


async def test_client_ledger_running_balance_and_void_excluded(client: AsyncClient) -> None:
    headers = await _signup(client, "ledger@example.com")
    cid = (await client.post("/clients", json={"name": "Arjun"}, headers=headers)).json()["id"]

    inv1 = (
        await client.post(
            "/invoices",
            json={
                "client_id": cid,
                "issue_date": "2026-12-01",
                "items": [{"description": "Phase 1", "quantity": "1", "unit_price_paise": 1000}],
            },
            headers=headers,
        )
    ).json()

    await client.post(
        f"/invoices/{inv1['id']}/payments",
        json={"amount_paise": 400, "paid_on": "2026-12-05", "method": "upi"},
        headers=headers,
    )

    inv2 = (
        await client.post(
            "/invoices",
            json={
                "client_id": cid,
                "issue_date": "2026-12-10",
                "items": [{"description": "Phase 2", "quantity": "1", "unit_price_paise": 500}],
            },
            headers=headers,
        )
    ).json()

    # Void invoice must be excluded from ledger
    void_inv = (
        await client.post(
            "/invoices",
            json={
                "client_id": cid,
                "issue_date": "2026-12-12",
                "items": [{"description": "Mistake", "quantity": "1", "unit_price_paise": 9999}],
            },
            headers=headers,
        )
    ).json()
    await client.post(f"/invoices/{void_inv['id']}/void", headers=headers)

    ledger_res = await client.get(f"/clients/{cid}/ledger", headers=headers)
    assert ledger_res.status_code == 200
    ledger = ledger_res.json()
    assert ledger["billed_paise"] == 1500
    assert ledger["paid_paise"] == 400
    assert ledger["outstanding_paise"] == 1100
    assert [e["reference"] for e in ledger["entries"]] == [
        inv1["number"],
        "RCPT-0001",
        inv2["number"],
    ]
    assert [e["running_balance_paise"] for e in ledger["entries"]] == [1000, 600, 1100]


async def test_business_summary_aggregates_and_top_5(client: AsyncClient) -> None:
    headers = await _signup(client, "summary@example.com")
    today_iso = datetime.now(UTC).date().isoformat()

    # Create 6 clients with distinct outstanding amounts (100, 200, 300, 400, 500, 600)
    # and 1 fully paid client (700 billed, 700 paid -> 0 outstanding).
    for i in range(1, 7):
        cid = (
            await client.post("/clients", json={"name": f"Client {i}"}, headers=headers)
        ).json()["id"]
        await client.post(
            "/invoices",
            json={
                "client_id": cid,
                "issue_date": today_iso,
                "items": [{"description": "Fee", "quantity": "1", "unit_price_paise": i * 100}],
            },
            headers=headers,
        )

    paid_cid = (
        await client.post("/clients", json={"name": "Paid Client"}, headers=headers)
    ).json()["id"]
    paid_inv = (
        await client.post(
            "/invoices",
            json={
                "client_id": paid_cid,
                "issue_date": today_iso,
                "items": [{"description": "Fee", "quantity": "1", "unit_price_paise": 700}],
            },
            headers=headers,
        )
    ).json()
    await client.post(
        f"/invoices/{paid_inv['id']}/payments",
        json={"amount_paise": 700, "paid_on": today_iso, "method": "bank_transfer"},
        headers=headers,
    )

    summary_res = await client.get("/summary", headers=headers)
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["total_outstanding_paise"] == 2100
    assert summary["collected_this_month_paise"] == 700
    assert summary["clients_with_balance_count"] == 6
    assert [c["outstanding_paise"] for c in summary["top_clients"]] == [600, 500, 400, 300, 200]


async def test_ledger_and_summary_tenant_isolation(client: AsyncClient) -> None:
    headers_a = await _signup(client, "la@example.com", "Biz A")
    headers_b = await _signup(client, "lb@example.com", "Biz B")

    cid_b = (await client.post("/clients", json={"name": "B Client"}, headers=headers_b)).json()[
        "id"
    ]
    await client.post(
        "/invoices",
        json={
            "client_id": cid_b,
            "issue_date": "2026-12-01",
            "items": [{"description": "Work", "quantity": "1", "unit_price_paise": 500}],
        },
        headers=headers_b,
    )

    assert (await client.get(f"/clients/{cid_b}/ledger", headers=headers_a)).status_code == 404
    summary_a = (await client.get("/summary", headers=headers_a)).json()
    assert summary_a["total_outstanding_paise"] == 0
    assert summary_a["clients_with_balance_count"] == 0
    assert summary_a["top_clients"] == []


async def test_summary_month_boundary_uses_asia_kolkata(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _signup(client, "tz@example.com", "TZ Biz")
    me = (await client.get("/auth/me", headers=headers)).json()
    business_id = int(me["business_id"])

    cid = (await client.post("/clients", json={"name": "TZ Client"}, headers=headers)).json()["id"]
    inv = (
        await client.post(
            "/invoices",
            json={
                "client_id": cid,
                "issue_date": "2026-11-30",
                "items": [{"description": "Work", "quantity": "1", "unit_price_paise": 1000}],
            },
            headers=headers,
        )
    ).json()

    await client.post(
        f"/invoices/{inv['id']}/payments",
        json={"amount_paise": 300, "paid_on": "2026-11-30", "method": "cash"},
        headers=headers,
    )
    await client.post(
        f"/invoices/{inv['id']}/payments",
        json={"amount_paise": 400, "paid_on": "2026-12-01", "method": "upi"},
        headers=headers,
    )

    # 2026-11-30T19:00:00Z is 2026-12-01 00:30:00 IST (already December in Asia/Kolkata).
    summary = await get_business_summary(
        db_session,
        business_id,
        now_utc=datetime(2026, 11, 30, 19, 0, tzinfo=UTC),
    )
    assert summary.collected_this_month_paise == 400
    assert summary.total_outstanding_paise == 300
