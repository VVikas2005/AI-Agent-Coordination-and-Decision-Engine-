from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.routes.scenarios import router as scenarios_router
from backend.database import get_database


def test_scenario_endpoint_requires_a_signed_in_user() -> None:
    app = FastAPI()
    app.include_router(scenarios_router)
    app.dependency_overrides[get_database] = lambda: None

    response = TestClient(app).post(
        "/api/scenarios/analyze",
        json={"scenario": "Improve customer onboarding."},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Sign in to continue."
