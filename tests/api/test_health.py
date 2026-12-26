from fastapi.testclient import TestClient

from habitboard.api.app import create_app


def test_health_reports_ok() -> None:
    response = TestClient(create_app()).get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_openapi_schema_is_served() -> None:
    schema = TestClient(create_app()).get("/openapi.json").json()

    assert "/api/v1/health" in schema["paths"]
