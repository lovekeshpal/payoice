import asyncio
from datetime import date
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.counters import allocate_next_number
from app.core.money import compute_invoice_totals_paise, compute_line_total_paise
from app.modules.auth.models import Business


async def _signup(client: AsyncClient, email: str, biz: str = "Biz") -> dict[str, str]:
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


async def _create_client(client: AsyncClient, headers: dict[str, str], name: str = "Acme") -> int:
    res = await client.post("/clients", json={"name": name}, headers=headers)
    assert res.status_code == 201
    return int(res.json()["id"])


def test_money_rounding_half_up_and_gst() -> None:
    # 1.5 * 101 = 151.5 -> 152 (half up)
    assert compute_line_total_paise(Decimal("1.50"), 101) == 152
    # 2.25 * 333 = 749.25 -> 749
    assert compute_line_total_paise(Decimal("2.25"), 333) == 749
    # 18% GST (1800 bps) on 10000 -> 1800, total 11800
    assert compute_invoice_totals_paise([10000], 1800) == (10000, 1800, 11800)
    # 10% (1000 bps) on 55 -> 5.5 -> 6 (half up), total 61
    assert compute_invoice_totals_paise([55], 1000) == (55, 6, 61)


async def test_invoices_require_auth(client: AsyncClient) -> None:
    assert (await client.post("/invoices", json={})).status_code == 401
    assert (await client.get("/invoices")).status_code == 401
    assert (await client.get("/invoices/1")).status_code == 401
    assert (await client.patch("/invoices/1", json={})).status_code == 401
    assert (await client.post("/invoices/1/void")).status_code == 401


async def test_create_invoice_totals_and_sequential_numbering(client: AsyncClient) -> None:
    headers_a = await _signup(client, "inva@example.com", "Biz A")
    headers_b = await _signup(client, "invb@example.com", "Biz B")
    cid_a = await _create_client(client, headers_a, "Client A")
    cid_b = await _create_client(client, headers_b, "Client B")

    res1 = await client.post(
        "/invoices",
        json={
            "client_id": cid_a,
            "issue_date": "2026-12-01",
            "tax_rate_bps": 1800,
            "items": [
                {"description": "Design", "quantity": "1.50", "unit_price_paise": 101},
                {"description": "Review", "quantity": "1.00", "unit_price_paise": 848},
            ],
        },
        headers=headers_a,
    )
    assert res1.status_code == 201
    inv1 = res1.json()
    assert inv1["number"] == "INV-0001"
    # line1=152, line2=848 -> subtotal=1000, tax=180 (18%), total=1180
    assert inv1["subtotal_paise"] == 1000
    assert inv1["tax_paise"] == 180
    assert inv1["total_paise"] == 1180
    assert inv1["payment_status"] == "unpaid"

    res2 = await client.post(
        "/invoices",
        json={
            "client_id": cid_a,
            "issue_date": "2026-12-02",
            "items": [{"description": "Site visit", "quantity": "1", "unit_price_paise": 500}],
        },
        headers=headers_a,
    )
    assert res2.status_code == 201
    assert res2.json()["number"] == "INV-0002"

    res_b = await client.post(
        "/invoices",
        json={
            "client_id": cid_b,
            "issue_date": "2026-12-02",
            "items": [{"description": "Plan", "quantity": "1", "unit_price_paise": 500}],
        },
        headers=headers_b,
    )
    assert res_b.status_code == 201
    assert res_b.json()["number"] == "INV-0001"


async def test_concurrent_number_allocation_has_no_duplicates(test_engine: AsyncEngine) -> None:
    async with AsyncSession(bind=test_engine, expire_on_commit=False) as setup_session:
        biz = Business(name="Concurrent Biz")
        setup_session.add(biz)
        await setup_session.commit()
        biz_id = biz.id

    async def _alloc() -> str:
        async with (
            AsyncSession(bind=test_engine, expire_on_commit=False) as session,
            session.begin(),
        ):
            return await allocate_next_number(session, biz_id, "invoice")

    try:
        numbers = await asyncio.gather(*[_alloc() for _ in range(5)])
        assert sorted(numbers) == [
            "INV-0001",
            "INV-0002",
            "INV-0003",
            "INV-0004",
            "INV-0005",
        ]
    finally:
        async with AsyncSession(bind=test_engine) as cleanup_session:
            await cleanup_session.execute(delete(Business).where(Business.id == biz_id))
            await cleanup_session.commit()


async def test_patch_and_void_blocked_after_payment_and_client_delete_409(
    client: AsyncClient,
) -> None:
    headers = await _signup(client, "lock@example.com")
    cid = await _create_client(client, headers)

    inv = (
        await client.post(
            "/invoices",
            json={
                "client_id": cid,
                "issue_date": date.today().isoformat(),
                "items": [{"description": "Work", "quantity": "1", "unit_price_paise": 1000}],
            },
            headers=headers,
        )
    ).json()

    # Client with invoice cannot be deleted
    del_client = await client.delete(f"/clients/{cid}", headers=headers)
    assert del_client.status_code == 409

    # PATCH works before payment
    patched = await client.patch(
        f"/invoices/{inv['id']}",
        json={"notes": "Updated note"},
        headers=headers,
    )
    assert patched.status_code == 200
    assert patched.json()["notes"] == "Updated note"

    # Record partial payment
    pay_res = await client.post(
        f"/invoices/{inv['id']}/payments",
        json={"amount_paise": 400, "paid_on": "2026-12-10", "method": "upi"},
        headers=headers,
    )
    assert pay_res.status_code == 201

    # PATCH and void are now 409
    assert (
        await client.patch(f"/invoices/{inv['id']}", json={"notes": "Blocked"}, headers=headers)
    ).status_code == 409
    assert (await client.post(f"/invoices/{inv['id']}/void", headers=headers)).status_code == 409


async def test_invoice_tenant_isolation(client: AsyncClient) -> None:
    headers_a = await _signup(client, "isoa@example.com", "Biz A")
    headers_b = await _signup(client, "isob@example.com", "Biz B")
    cid_a = await _create_client(client, headers_a, "Client A")
    cid_b = await _create_client(client, headers_b, "Client B")

    # Cannot create invoice for another business's client
    cross_create = await client.post(
        "/invoices",
        json={
            "client_id": cid_b,
            "issue_date": "2026-12-01",
            "items": [{"description": "X", "quantity": "1", "unit_price_paise": 100}],
        },
        headers=headers_a,
    )
    assert cross_create.status_code == 404

    inv_b = (
        await client.post(
            "/invoices",
            json={
                "client_id": cid_b,
                "issue_date": "2026-12-01",
                "items": [{"description": "B work", "quantity": "1", "unit_price_paise": 100}],
            },
            headers=headers_b,
        )
    ).json()

    assert (await client.get("/invoices", headers=headers_a)).json() == []
    assert (await client.get(f"/invoices/{inv_b['id']}", headers=headers_a)).status_code == 404
    assert (
        await client.patch(
            f"/invoices/{inv_b['id']}",
            json={"notes": "Nope"},
            headers=headers_a,
        )
    ).status_code == 404
    assert (
        await client.post(f"/invoices/{inv_b['id']}/void", headers=headers_a)
    ).status_code == 404
    assert cid_a != cid_b
