"""Voice form filling: every value from the language model is checked against fixed lists and ranges."""
from fastapi.testclient import TestClient

from app.main import app
from app.routes import voice


def test_report_fields_are_validated():
    raw = {"district": "egodavari", "crop": "csr_rice", "season": "kharif", "year": 2026, "yield_q_acre": "18",
           "problems": ["flooding", "low_price", "aliens", "flooding"], "phone": None, "place_heard": "Kakinada"}
    out = voice._clean_form("report", raw)
    assert out == {"district": "egodavari", "place_heard": "Kakinada", "crop": "csr_rice", "season": "kharif", "year": 2026,
                   "yield_q_acre": 18.0, "problems": ["flooding", "low_price"]}
    bad = voice._clean_form("report", {"district": "hyderabad", "crop": "mango", "season": "summer", "year": 1990, "yield_q_acre": 9000})
    assert bad == {"problems": []}


def test_ask_fields_are_validated():
    out = voice._clean_form("ask", {"district": "nellore", "crop": "rice", "question": "<b>Leaves turning yellow</b>, what to do?",
                                    "phone": "+91 98480 12345", "yes_no": "yes"})
    assert out["district"] == "nellore" and out["crop"] == "rice" and out["phone"] == "9848012345" and out["yes_no"] == "yes"
    assert out["question"] == "<b>Leaves turning yellow</b>, what to do?"   # kept as text; pages show it with textContent
    assert voice._clean_form("ask", {"crop": "salicornia", "question": "a", "phone": "12345"}) == {}


def test_form_endpoint_rejects_unknown_forms():
    c = TestClient(app)
    assert c.post("/api/voice/form", json={"form": "login", "transcript": "hello"}).status_code == 422
    assert c.post("/api/voice/form", json={"form": "ask", "transcript": "hello", "asked": "password"}).status_code == 422


def test_brackish_and_water_ec_are_checked():
    out = voice._clean({"brackish": True, "water_ec": "6.5"})
    assert out == {"brackish": True, "water_ec": 6.5}
    assert voice._clean({"brackish": "yes", "water_ec": 500}) == {}
