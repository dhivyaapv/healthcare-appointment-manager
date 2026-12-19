"""End-to-end API test on SQLite with the LLM mocked (no network, no secrets)."""
import json
import os

os.environ["DATABASE_URL"] = "sqlite:///./test_api.db"
os.environ["GROQ_API_KEY"] = "test"

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import Base, engine


def fake_llm(messages):
    return json.dumps({
        "urgency_level": "Low", "chief_complaint": "cough", "symptoms_extracted": ["cough"],
        "duration": None, "red_flags": [], "recommended_specialty": "Cardiology",
        "suggested_questions": ["a?", "b?", "c?"], "reasoning": "mild",
    })


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield TestClient(app)
    Base.metadata.drop_all(engine)
    if os.path.exists("test_api.db"):
        os.remove("test_api.db")


def _auth(client, email, role="patient", specialty=None):
    client.post("/auth/signup", json={"email": email, "password": "pw12345!", "full_name": email.split("@")[0],
                                      "role": role, "specialty": specialty})
    tok = client.post("/auth/login", data={"username": email, "password": "pw12345!"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_full_flow(client, monkeypatch):
    monkeypatch.setattr("app.ai.triage._call_llm", fake_llm)
    patient = _auth(client, "pat@example.com")
    doctor = _auth(client, "doc@example.com", "doctor", "Cardiology")
    doc_id = client.get("/appointments/doctors-list").json()[0]["id"]

    # preview endpoint: LLM says Low but guardrail must escalate
    r = client.post("/ai/triage", json={"symptoms": "crushing chest pain and arm numbness"}, headers=patient)
    assert r.status_code == 200 and r.json()["urgency_level"] == "Emergency" and r.json()["guardrail_triggered"]

    # booking stores AI triage
    b = client.post("/appointments/book", headers=patient, json={
        "doctor_id": doc_id, "appointment_time": "2030-01-01T10:00:00", "symptoms": "mild cough for 2 days"})
    assert b.status_code == 201, b.text
    body = b.json()
    assert body["urgency_level"] == "Low" and json.loads(body["ai_pre_visit_summary"])["source"] == "llm+rules"

    # doctor sees patient name + urgency
    rows = client.get("/appointments/doctor", headers=doctor).json()
    assert rows[0]["patient_name"] == "pat" and rows[0]["urgency_level"] == "Low"

    # visit notes -> post-visit summary (LLM mocked as plain text)
    monkeypatch.setattr("app.ai.post_visit._call_llm_text", lambda m: "Plain summary")
    n = client.post(f"/appointments/{body['id']}/visit-notes", headers=doctor,
                    json={"doctor_notes": "Viral cough", "prescription": "Rest"})
    assert n.status_code == 200 and n.json()["ai_post_visit_summary"] == "Plain summary"

    # patient cancels another booking; others cannot
    b2 = client.post("/appointments/book", headers=patient, json={
        "doctor_id": doc_id, "appointment_time": "2030-01-01T11:00:00"}).json()
    assert client.delete(f"/appointments/{b2['id']}", headers=doctor).status_code == 403
    assert client.delete(f"/appointments/{b2['id']}", headers=patient).status_code == 200


def test_booking_survives_llm_outage(client, monkeypatch):
    def boom(_):
        raise TimeoutError

    monkeypatch.setattr("app.ai.triage._call_llm", boom)
    patient = _auth(client, "pat2@example.com")
    doc_id = client.get("/appointments/doctors-list").json()[0]["id"]
    b = client.post("/appointments/book", headers=patient, json={
        "doctor_id": doc_id, "appointment_time": "2030-01-02T10:00:00", "symptoms": "sore throat"})
    assert b.status_code == 201 and b.json()["urgency_level"] == "Medium"
    assert json.loads(b.json()["ai_pre_visit_summary"])["needs_manual_review"] is True


def test_slots_seed_and_no_clash(client, monkeypatch):
    from app.database import SessionLocal
    from app.seed import seed_demo_doctors, DEMO_DOCTORS

    monkeypatch.setattr("app.ai.triage._call_llm", fake_llm)
    with SessionLocal() as db:
        assert seed_demo_doctors(db) == 0            # doctors already exist -> startup seed does nothing
        assert seed_demo_doctors(db, only_if_empty=False) == len(DEMO_DOCTORS)
        assert seed_demo_doctors(db, only_if_empty=False) == 0   # idempotent

    docs = {d["full_name"]: d for d in client.get("/appointments/doctors-list").json()}
    assert len({d["specialty"] for d in docs.values()}) >= 8
    priya, vikram = docs["Priya Raman"], docs["Vikram Rao"]

    morning = client.get("/appointments/available-slots", params={"doctor_id": priya["id"], "date": "2030-03-04"}).json()
    afternoon = client.get("/appointments/available-slots", params={"doctor_id": vikram["id"], "date": "2030-03-04"}).json()
    assert morning[0]["time"] == "09:00" and morning[-1]["time"] == "12:30"      # 9-13, 30 min
    assert afternoon[0]["time"] == "14:00" and afternoon[1]["time"] == "14:15"   # 14-17, 15 min
    assert all(s["time"] != "13:00" for s in morning + afternoon)                # lunch

    patient = _auth(client, "pat3@example.com")
    ok = client.post("/appointments/book", headers=patient, json={"doctor_id": priya["id"], "appointment_time": "2030-03-04T09:30:00"})
    assert ok.status_code == 201
    again = client.post("/appointments/book", headers=patient, json={"doctor_id": priya["id"], "appointment_time": "2030-03-04T09:30:00"})
    assert again.status_code == 400                                              # double booking blocked
    outside = client.post("/appointments/book", headers=patient, json={"doctor_id": priya["id"], "appointment_time": "2030-03-04T15:00:00"})
    assert outside.status_code == 400                                            # outside her hours

    after = client.get("/appointments/available-slots", params={"doctor_id": priya["id"], "date": "2030-03-04"}).json()
    assert next(s for s in after if s["time"] == "09:30") ["reason"] == "booked"
