from fastapi.testclient import TestClient


def test_health_reports_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_openapi_describes_the_api(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert {path for path in paths if not path.startswith("/api/v1/admin/")} == {
        "/manifest.json",
        "/healthz",
        "/badge",
        "/api/v1/health",
        "/api/v1/session",
        "/api/v1/setup",
        "/api/v1/setup/qr.svg",
        "/api/v1/board",
        "/api/v1/events",
        "/api/v1/screens",
        "/api/v1/habits/{habit_id}/reasons/{person_id}",
        "/api/v1/history",
        "/api/v1/history/{habit_id}/{person_id}/{day}",
        "/api/v1/habits/order",
        "/api/v1/habits/{habit_id}",
        "/api/v1/studies",
        "/api/v1/suggestions/{key}/accept",
        "/api/v1/suggestions/{key}/dismiss",
        "/api/v1/completions",
        "/api/v1/completions/{completion_id}",
    }
