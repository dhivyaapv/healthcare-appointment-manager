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
