"""HTTP surface: health, auth and the error shape."""

import pytest
from fastapi.testclient import TestClient

import main as app_main


@pytest.fixture
def client():
    return TestClient(app_main.app)


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.parametrize("path", ["/api/projects/", "/api/projects/00000000-0000-0000-0000-000000000000"])
def test_project_routes_require_a_token(client, path):
    assert client.get(path).status_code in (401, 403)
