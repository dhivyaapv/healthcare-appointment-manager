import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app import auth, models, schemas
from app.ai.schemas import TriageResult
from app.ai.triage import triage_symptoms
from app.database import get_db

router = APIRouter(prefix="/ai", tags=["AI"])

# Tiny in-memory limiter (per user, per process) to protect the LLM quota. Use Redis if you scale out.
_WINDOW_S, _MAX_CALLS = 60, 8
_calls = defaultdict(deque)


def _rate_limit(user_id: int):
    now, q = time.time(), _calls[user_id]
    while q and now - q[0] > _WINDOW_S:
        q.popleft()
    if len(q) >= _MAX_CALLS:
        raise HTTPException(status_code=429, detail="Too many AI requests. Please wait a minute.")
    q.append(now)


@router.post("/triage", response_model=TriageResult)
async def triage(
    body: schemas.TriageRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    """Preview triage while the patient is typing symptoms (nothing is stored)."""
    _rate_limit(current_user.id)
    specialties = sorted({d.specialty for d in db.query(models.Doctor).all() if d.specialty})
    return await run_in_threadpool(triage_symptoms, body.symptoms, specialties)
