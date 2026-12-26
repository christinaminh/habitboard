from fastapi.testclient import TestClient


def test_health_reports_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_openapi_describes_the_api(client: TestClient) -> None:
    assert set(client.get("/openapi.json").json()["paths"]) == {
        "/api/v1/health",
        "/api/v1/board",
        "/api/v1/events",
        "/api/v1/screens",
        "/api/v1/completions",
        "/api/v1/completions/{completion_id}",
    }
