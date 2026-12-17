def test_category_list_requires_login(client):
    assert client.get("/shots/categories").status_code == 401


def test_category_list_has_version_and_other(client, wookyung):
    response = client.get("/shots/categories", headers=wookyung)
    assert response.status_code == 200
    body = response.json()
    assert body["category_version"] > 0
    assert body["items"][-1]["category_id"] == "other"
    assert [item["order"] for item in body["items"]] == sorted(item["order"] for item in body["items"])
    assert body["retired"] == []


def test_unchanged_category_list_returns_304(client, wookyung):
    etag = client.get("/shots/categories", headers=wookyung).headers["etag"]
    cached = client.get("/shots/categories", headers={**wookyung, "If-None-Match": f'W/{etag}, "outdated"'})
    assert cached.status_code == 304
    assert cached.content == b""
    assert cached.headers["etag"] == etag
    updated = client.get("/shots/categories", headers={**wookyung, "If-None-Match": '"outdated"'})
    assert updated.status_code == 200
