import joblib
import pytest
from fastapi.testclient import TestClient

from app.db import make_engine
from app.demo import USERS, seed
from app.features import FEATURES
from app.main import create_app
from tests.toy import ToyModel

PASSWORDS = {name: f"test-{name}" for name in USERS}


@pytest.fixture(scope="session")
def model_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("model") / "models.joblib"
    models = {week: {"toy": ToyModel()} for week in range(3, 15)}
    content = {"features": FEATURES, "chosen": "toy", "models": models}
    joblib.dump(content, path)
    return path


@pytest.fixture
def app(tmp_path, model_path):
    engine = make_engine(f"sqlite:///{(tmp_path / 'api.db').as_posix()}")
    app = create_app(engine, model_path, report_dir=tmp_path, frontend=tmp_path / "none")
    app.state.course_id = seed(engine, model_path, PASSWORDS)
    yield app
    engine.dispose()


@pytest.fixture
def login(app):
    def as_user(name: str | None) -> TestClient:
        client = TestClient(app)
        if name:
            answer = client.post("/api/login", json={"username": name, "password": PASSWORDS[name]})
            assert answer.status_code == 200
        return client

    return as_user
