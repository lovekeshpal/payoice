from httpx import AsyncClient


async def test_create_client_returns_201(client: AsyncClient) -> None:
    payload = {
        "name": "Aarav Mehta",
        "phone": "+919876543210",
        "email": "aarav@example.com",
    }
    response = await client.post("/clients", json=payload)

    assert response.status_code == 201
    data = response.json()
    assert isinstance(data["id"], int)
    assert data["name"] == "Aarav Mehta"
    assert data["phone"] == "+919876543210"
    assert data["email"] == "aarav@example.com"
    assert "created_at" in data
    assert "updated_at" in data


async def test_create_client_validation_errors(client: AsyncClient) -> None:
    empty_name = await client.post("/clients", json={"name": ""})
    assert empty_name.status_code == 422

    bad_email = await client.post(
        "/clients",
        json={"name": "Valid Name", "email": "not-an-email"},
    )
    assert bad_email.status_code == 422


async def test_list_clients_pagination_and_search(client: AsyncClient) -> None:
    names = ["Zara Studio", "Aarav Architects", "Beta Builders", "aarav Design"]
    for name in names:
        res = await client.post("/clients", json={"name": name})
        assert res.status_code == 201

    page_one = await client.get("/clients", params={"limit": 2, "offset": 0})
    assert page_one.status_code == 200
    assert [item["name"] for item in page_one.json()] == ["Zara Studio", "Aarav Architects"]

    page_two = await client.get("/clients", params={"limit": 2, "offset": 2})
    assert page_two.status_code == 200
    assert [item["name"] for item in page_two.json()] == ["Beta Builders", "aarav Design"]

    search = await client.get("/clients", params={"q": "AARAV"})
    assert search.status_code == 200
    assert [item["name"] for item in search.json()] == ["Aarav Architects", "aarav Design"]

    invalid_limit = await client.get("/clients", params={"limit": 101})
    assert invalid_limit.status_code == 422


async def test_list_clients_search_escapes_wildcards(client: AsyncClient) -> None:
    for name in ["50% Studio", "500 Studio", "50_Studio"]:
        res = await client.post("/clients", json={"name": name})
        assert res.status_code == 201

    search = await client.get("/clients", params={"q": "50%"})
    assert search.status_code == 200
    assert [item["name"] for item in search.json()] == ["50% Studio"]


async def test_get_client_200_and_404(client: AsyncClient) -> None:
    created = await client.post("/clients", json={"name": "Studio Nine"})
    client_id = created.json()["id"]

    found = await client.get(f"/clients/{client_id}")
    assert found.status_code == 200
    assert found.json()["name"] == "Studio Nine"

    missing = await client.get("/clients/999999")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Client not found"}


async def test_patch_client_200_and_404(client: AsyncClient) -> None:
    created = await client.post(
        "/clients",
        json={"name": "Old Name", "phone": "1111111111", "email": "old@example.com"},
    )
    client_id = created.json()["id"]

    updated = await client.patch(
        f"/clients/{client_id}",
        json={"name": "New Name"},
    )
    assert updated.status_code == 200
    data = updated.json()
    assert data["name"] == "New Name"
    assert data["phone"] == "1111111111"
    assert data["email"] == "old@example.com"

    invalid_empty = await client.patch(f"/clients/{client_id}", json={"name": ""})
    assert invalid_empty.status_code == 422

    invalid_null = await client.patch(f"/clients/{client_id}", json={"name": None})
    assert invalid_null.status_code == 422

    missing = await client.patch("/clients/999999", json={"name": "Ghost"})
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Client not found"}


async def test_delete_client_204_and_404(client: AsyncClient) -> None:
    created = await client.post("/clients", json={"name": "Temp Client"})
    client_id = created.json()["id"]

    deleted = await client.delete(f"/clients/{client_id}")
    assert deleted.status_code == 204
    assert deleted.content == b""

    after_delete = await client.get(f"/clients/{client_id}")
    assert after_delete.status_code == 404

    missing = await client.delete("/clients/999999")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Client not found"}
