from httpx import AsyncClient


async def _auth_headers(client: AsyncClient, email: str, business_name: str = "Test Biz") -> dict[str, str]:
    res = await client.post(
        "/auth/signup",
        json={
            "business_name": business_name,
            "full_name": "Owner",
            "email": email,
            "password": "password123",
        },
    )
    assert res.status_code == 201
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_clients_require_authentication(client: AsyncClient) -> None:
    assert (await client.post("/clients", json={"name": "Anon"})).status_code == 401
    assert (await client.get("/clients")).status_code == 401
    assert (await client.get("/clients/1")).status_code == 401
    assert (await client.patch("/clients/1", json={"name": "Anon"})).status_code == 401
    assert (await client.delete("/clients/1")).status_code == 401


async def test_create_client_returns_201(client: AsyncClient) -> None:
    headers = await _auth_headers(client, "create@example.com")
    payload = {
        "name": "Aarav Mehta",
        "phone": "+919876543210",
        "email": "aarav@example.com",
    }
    response = await client.post("/clients", json=payload, headers=headers)

    assert response.status_code == 201
    data = response.json()
    assert isinstance(data["id"], int)
    assert data["name"] == "Aarav Mehta"
    assert data["phone"] == "+919876543210"
    assert data["email"] == "aarav@example.com"
    assert "created_at" in data
    assert "updated_at" in data


async def test_create_client_validation_errors(client: AsyncClient) -> None:
    headers = await _auth_headers(client, "val@example.com")
    empty_name = await client.post("/clients", json={"name": ""}, headers=headers)
    assert empty_name.status_code == 422

    bad_email = await client.post(
        "/clients",
        json={"name": "Valid Name", "email": "not-an-email"},
        headers=headers,
    )
    assert bad_email.status_code == 422


async def test_list_clients_pagination_and_search(client: AsyncClient) -> None:
    headers = await _auth_headers(client, "list@example.com")
    names = ["Zara Studio", "Aarav Architects", "Beta Builders", "aarav Design"]
    for name in names:
        res = await client.post("/clients", json={"name": name}, headers=headers)
        assert res.status_code == 201

    page_one = await client.get("/clients", params={"limit": 2, "offset": 0}, headers=headers)
    assert page_one.status_code == 200
    assert [item["name"] for item in page_one.json()] == ["Zara Studio", "Aarav Architects"]

    page_two = await client.get("/clients", params={"limit": 2, "offset": 2}, headers=headers)
    assert page_two.status_code == 200
    assert [item["name"] for item in page_two.json()] == ["Beta Builders", "aarav Design"]

    search = await client.get("/clients", params={"q": "AARAV"}, headers=headers)
    assert search.status_code == 200
    assert [item["name"] for item in search.json()] == ["Aarav Architects", "aarav Design"]

    invalid_limit = await client.get("/clients", params={"limit": 101}, headers=headers)
    assert invalid_limit.status_code == 422


async def test_list_clients_search_escapes_wildcards(client: AsyncClient) -> None:
    headers = await _auth_headers(client, "escape@example.com")
    for name in ["50% Studio", "500 Studio", "50_Studio"]:
        res = await client.post("/clients", json={"name": name}, headers=headers)
        assert res.status_code == 201

    search = await client.get("/clients", params={"q": "50%"}, headers=headers)
    assert search.status_code == 200
    assert [item["name"] for item in search.json()] == ["50% Studio"]


async def test_get_client_200_and_404(client: AsyncClient) -> None:
    headers = await _auth_headers(client, "get@example.com")
    created = await client.post("/clients", json={"name": "Studio Nine"}, headers=headers)
    client_id = created.json()["id"]

    found = await client.get(f"/clients/{client_id}", headers=headers)
    assert found.status_code == 200
    assert found.json()["name"] == "Studio Nine"

    missing = await client.get("/clients/999999", headers=headers)
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Client not found"}


async def test_patch_client_200_and_404(client: AsyncClient) -> None:
    headers = await _auth_headers(client, "patch@example.com")
    created = await client.post(
        "/clients",
        json={"name": "Old Name", "phone": "1111111111", "email": "old@example.com"},
        headers=headers,
    )
    client_id = created.json()["id"]

    updated = await client.patch(
        f"/clients/{client_id}",
        json={"name": "New Name"},
        headers=headers,
    )
    assert updated.status_code == 200
    data = updated.json()
    assert data["name"] == "New Name"
    assert data["phone"] == "1111111111"
    assert data["email"] == "old@example.com"

    invalid_empty = await client.patch(
        f"/clients/{client_id}",
        json={"name": ""},
        headers=headers,
    )
    assert invalid_empty.status_code == 422

    invalid_null = await client.patch(
        f"/clients/{client_id}",
        json={"name": None},
        headers=headers,
    )
    assert invalid_null.status_code == 422

    missing = await client.patch("/clients/999999", json={"name": "Ghost"}, headers=headers)
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Client not found"}


async def test_delete_client_204_and_404(client: AsyncClient) -> None:
    headers = await _auth_headers(client, "delete@example.com")
    created = await client.post("/clients", json={"name": "Temp Client"}, headers=headers)
    client_id = created.json()["id"]

    deleted = await client.delete(f"/clients/{client_id}", headers=headers)
    assert deleted.status_code == 204
    assert deleted.content == b""

    after_delete = await client.get(f"/clients/{client_id}", headers=headers)
    assert after_delete.status_code == 404

    missing = await client.delete("/clients/999999", headers=headers)
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Client not found"}


async def test_tenant_isolation_between_businesses(client: AsyncClient) -> None:
    headers_a = await _auth_headers(client, "a@example.com", "Business A")
    headers_b = await _auth_headers(client, "b@example.com", "Business B")

    client_a = (await client.post("/clients", json={"name": "Client A"}, headers=headers_a)).json()
    client_b = (await client.post("/clients", json={"name": "Client B"}, headers=headers_b)).json()

    list_a = await client.get("/clients", headers=headers_a)
    assert list_a.status_code == 200
    assert [c["id"] for c in list_a.json()] == [client_a["id"]]

    get_b_as_a = await client.get(f"/clients/{client_b['id']}", headers=headers_a)
    assert get_b_as_a.status_code == 404

    patch_b_as_a = await client.patch(
        f"/clients/{client_b['id']}",
        json={"name": "Hijacked"},
        headers=headers_a,
    )
    assert patch_b_as_a.status_code == 404

    delete_b_as_a = await client.delete(f"/clients/{client_b['id']}", headers=headers_a)
    assert delete_b_as_a.status_code == 404

    still_exists_for_b = await client.get(f"/clients/{client_b['id']}", headers=headers_b)
    assert still_exists_for_b.status_code == 200
    assert still_exists_for_b.json()["name"] == "Client B"
