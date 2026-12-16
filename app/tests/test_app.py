def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok", "database": "up"}


def test_create_and_redirect_short_url(client):
    create_resp = client.post(
        "/api/v1/urls",
        json={"url": "https://kubernetes.io/docs/home/"},
    )
    assert create_resp.status_code == 201
    data = create_resp.get_json()
    short_code = data["short_code"]
    assert data["original_url"] == "https://kubernetes.io/docs/home/"
    assert data["clicks"] == 0

    redirect_resp = client.get(f"/{short_code}")
    assert redirect_resp.status_code == 302
    assert redirect_resp.headers["Location"] == "https://kubernetes.io/docs/home/"
    assert redirect_resp.cache_control.no_store is True

    stats_resp = client.get(f"/api/v1/urls/{short_code}")
    assert stats_resp.status_code == 200
    assert stats_resp.get_json()["clicks"] == 1


def test_create_invalid_url_returns_400(client):
    resp = client.post("/api/v1/urls", json={"url": "not-a-valid-url"})
    assert resp.status_code == 400


def test_duplicate_custom_code_returns_409(client):
    payload = {"url": "https://example.com", "custom_code": "demo123"}
    first = client.post("/api/v1/urls", json=payload)
    assert first.status_code == 201

    second = client.post("/api/v1/urls", json=payload)
    assert second.status_code == 409


def test_missing_short_code_returns_404(client):
    assert client.get("/nonexistent").status_code == 404
    assert client.get("/api/v1/urls/nonexistent").status_code == 404


def test_metrics_uses_route_template_label(client):
    client.post(
        "/api/v1/urls",
        json={"url": "https://example.org", "custom_code": "promtest"},
    )
    client.get("/promtest")

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200
    body = metrics_resp.get_data(as_text=True)

    assert "http_requests_total{" in body
    assert 'endpoint="/<short_code>"' in body
    assert 'endpoint="/promtest"' not in body
