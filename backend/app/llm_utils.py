"""Backwards-compatible facade over app.ai (kept so existing imports keep working)."""
import json

from app.ai.post_visit import generate_patient_summary
from app.ai.triage import triage_symptoms


def generate_pre_visit_summary(symptoms: str, available_specialties=None):
    result = triage_symptoms(symptoms, available_specialties)
    return {
        "urgency_level": result.urgency_level.value,
        "summary": json.dumps(result.model_dump(mode="json")),
        "triage": result,
    }


def generate_post_visit_summary(clinical_notes: str) -> str:
    return generate_patient_summary(clinical_notes)
