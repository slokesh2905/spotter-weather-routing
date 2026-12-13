def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_browser_can_post_json_from_configured_frontend(client, settings):
    origin = "http://localhost:5173"
    settings.CORS_ALLOWED_ORIGINS = [origin]
    response = client.options("/api/plan", HTTP_ORIGIN=origin,
                              HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
                              HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type")
    assert response.headers.get("Access-Control-Allow-Origin") == origin
    assert "POST" in response.headers["Access-Control-Allow-Methods"]
    assert "content-type" in response.headers["Access-Control-Allow-Headers"]
