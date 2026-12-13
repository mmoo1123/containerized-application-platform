
import pytest

from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoints(client):

    live = client.get("/health/live")

    assert live.status_code == 200
    assert live.json()["status"] == "ok"

    ready = client.get("/health/ready")

    assert ready.status_code == 200
    assert ready.json()["database"] == "connected"
    assert ready.json()["redis"] == "connected"


def test_task_crud_lifecycle(client):

    # Create
    response = client.post(
        "/api/v1/tasks",
        json={
            "title": "Integration Test",
            "description": "Test PostgreSQL CRUD"
        }
    )

    assert response.status_code == 201

    task_id = response.json()["id"]

    # Read
    response = client.get(f"/api/v1/tasks/{task_id}")

    assert response.status_code == 200
    assert response.json()["title"] == "Integration Test"

    # Update
    response = client.patch(
        f"/api/v1/tasks/{task_id}",
        json={"is_completed": True}
    )

    assert response.status_code == 200
    assert response.json()["is_completed"] is True

    # List
    response = client.get("/api/v1/tasks")

    assert response.status_code == 200
    assert len(response.json()) == 1

    # Delete
    response = client.delete(f"/api/v1/tasks/{task_id}")

    assert response.status_code == 204

    # Verify deletion
    response = client.get(f"/api/v1/tasks/{task_id}")

    assert response.status_code == 404


def test_invalid_task_data(client):

    response = client.post(
        "/api/v1/tasks",
        json={"title": ""}
    )

    assert response.status_code == 422


def test_nonexistent_task_returns_404(client):

    response = client.get("/api/v1/tasks/999999")

    assert response.status_code == 404


def test_background_job_is_enqueued(client):

    task_response = client.post(
        "/api/v1/tasks",
        json={
            "title": "Background Job Test",
            "description": "Test Redis Queue"
        }
    )

    assert task_response.status_code == 201

    task_id = task_response.json()["id"]

    response = client.post(
        f"/api/v1/tasks/{task_id}/process"
    )

    assert response.status_code == 202

    job_id = response.json()["job_id"]

    assert response.json()["status"] == "queued"

    # Verify job status endpoint
    status_response = client.get(
        f"/api/v1/jobs/{job_id}"
    )

    assert status_response.status_code == 200
    assert status_response.json()["status"] == "queued"
