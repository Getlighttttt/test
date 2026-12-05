"""API tests of the FastAPI wrapper. Run from Ethical_AI_Project:  python -m pytest -q tests"""
import pytest

pytest.importorskip("shap")
pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

KEY = {"X-API-Key": "dev-ml-key"}
OK = {"machineId": "M-1", "type": "L", "airTemperatureK": 298.9, "processTemperatureK": 310.2,
      "rotationalSpeedRpm": 2737, "torqueNm": 8.8, "toolWearMin": 142}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:          # runs lifespan -> loads the model
        yield c


def test_health_open(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["modelReady"] is True


def test_predict_requires_key(client):
    assert client.post("/predict", json=OK).status_code == 401


def test_predict_contract(client):
    r = client.post("/predict", json=OK, headers=KEY)
    assert r.status_code == 200
    d = r.json()
    for k in ("prediction", "explanation", "recommendation", "humanOversight", "modelVersion"):
        assert k in d
    assert 0 <= d["prediction"]["failureProbability"] <= 1


def test_invalid_type_rejected(client):
    assert client.post("/predict", json={**OK, "type": "X"}, headers=KEY).status_code == 422


def test_model_info(client):
    d = client.get("/model-info", headers=KEY).json()
    assert d["alertThresholds"] and d["limitations"]
