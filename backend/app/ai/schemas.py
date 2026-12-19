"""Typed contract for everything the LLM triage layer returns."""
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class Urgency(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    EMERGENCY = "Emergency"


URGENCY_RANK = {Urgency.LOW: 0, Urgency.MEDIUM: 1, Urgency.HIGH: 2, Urgency.EMERGENCY: 3}


def max_urgency(a: Urgency, b: Urgency) -> Urgency:
    return a if URGENCY_RANK[a] >= URGENCY_RANK[b] else b


class LLMTriageOutput(BaseModel):
    """What we ask the model for. Validated strictly; anything else triggers a repair retry."""

    urgency_level: Urgency
    chief_complaint: str = Field(min_length=2, max_length=200)
    symptoms_extracted: List[str] = Field(default_factory=list, max_length=12)
    duration: Optional[str] = Field(default=None, max_length=80)
    red_flags: List[str] = Field(default_factory=list, max_length=8)
    recommended_specialty: Optional[str] = Field(default=None, max_length=80)
    suggested_questions: List[str] = Field(min_length=1, max_length=5)
    reasoning: str = Field(default="", max_length=400)

    @field_validator("urgency_level", mode="before")
    @classmethod
    def _normalise_urgency(cls, v):
        return v.strip().capitalize() if isinstance(v, str) else v


class TriageResult(BaseModel):
    """What the API returns to the app (LLM output + guardrail metadata)."""

    urgency_level: Urgency
    chief_complaint: str
    symptoms_extracted: List[str] = []
    duration: Optional[str] = None
    red_flags: List[str] = []
    recommended_specialty: Optional[str] = None
    suggested_questions: List[str] = []
    reasoning: str = ""
    # --- provenance / safety metadata ---
    source: str  # "llm+rules" | "rules_only"
    guardrail_triggered: bool = False  # a deterministic rule raised the urgency
    needs_manual_review: bool = False  # LLM unavailable/invalid: a human must read the symptoms
    emergency_message: Optional[str] = None
    model: Optional[str] = None
    latency_ms: Optional[int] = None
    disclaimer: str = (
        "This is an AI-generated pre-visit summary to help your care team prepare. "
        "It is not a diagnosis. If you feel unsafe or your symptoms get worse, seek emergency care."
    )
