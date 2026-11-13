import pytest

from app.config import JudgeConfig, Provider, Settings
from app.db import Database


@pytest.fixture
def db():
    return Database(":memory:")


@pytest.fixture
def settings(tmp_path):
    return Settings(
        zhihu_secrets=("secret-a", "secret-b"),
        providers=(
            Provider("opencode-go", "https://oc.test/v1", "k1", "m1", session_header="x-opencode-session"),
            Provider("deepseek", "https://ds.test", "k2", "m2"),
        ),
        judges=(JudgeConfig("jev", "https://jev.test/systemone", "k1", "jev"),
                JudgeConfig("pplx", "https://or.test/decisions", "k3", "pplx")),
        db_path=tmp_path / "t.db",
        zhihu_interval=0.6,
    )


class FakeSleep:
    def __init__(self):
        self.calls = []

    async def __call__(self, s):
        self.calls.append(s)


@pytest.fixture
def fake_sleep():
    return FakeSleep()
