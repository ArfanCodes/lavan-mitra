import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DB_PATH"] = os.path.join(_tmp, "test.db")
os.environ["AUDIO_CACHE_DIR"] = os.path.join(_tmp, "audio")
os.environ["DEMO_ACCOUNTS"] = '{"admin":"AdminPass1234","officer.krishna":"Krishna12345","officer.kachchh":"Kachchh12345","planner":"Planner12345","nutrition":"Nutrition1234"}'

import pytest


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    from app import security
    security.limiter._hits.clear()
    yield
