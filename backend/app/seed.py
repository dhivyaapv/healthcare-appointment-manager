"""Demo doctors: different names, departments and working hours (so their slots differ).

Runs automatically at startup ONLY when the doctors table is empty.
Manual run (adds any missing ones):  python -m app.seed
Doctor logins: email below + DEMO_DOCTOR_PASSWORD (env). If that env var is not set, a random
password is used, so nobody can log in as these doctors by guessing.
"""
import os
import secrets
from datetime import time

from sqlalchemy.orm import Session

from app import auth, models

# (name, email, specialty, bio, start, end, slot_minutes)
DEMO_DOCTORS = [
    ("Lakshmi Venkatesh", "lakshmi.venkatesh@example.com", "General Medicine", "Family physician, 15 years of experience.", time(9, 0), time(17, 0), 20),
    ("Imran Sheikh", "imran.sheikh@example.com", "General Medicine", "General practice and preventive health checkups.", time(10, 0), time(16, 0), 30),
    ("Priya Raman", "priya.raman@example.com", "Cardiology", "Interventional cardiologist.", time(9, 0), time(13, 0), 30),
    ("Arjun Mehta", "arjun.mehta@example.com", "Cardiology", "Heart failure and hypertension specialist.", time(14, 0), time(17, 0), 30),
    ("Kavitha Subramanian", "kavitha.subramanian@example.com", "Dermatology", "Skin, hair and allergy care.", time(10, 0), time(16, 0), 15),
    ("Rohan Iyer", "rohan.iyer@example.com", "Orthopedics", "Sports injuries and joint replacement.", time(9, 0), time(17, 0), 30),
    ("Meera Nair", "meera.nair@example.com", "Pediatrics", "Child health and vaccinations.", time(9, 0), time(15, 0), 20),
    ("Sanjay Kumar", "sanjay.kumar@example.com", "Neurology", "Headache, epilepsy and stroke care.", time(11, 0), time(17, 0), 30),
    ("Ananya Das", "ananya.das@example.com", "Gastroenterology", "Digestive and liver disorders.", time(9, 0), time(13, 0), 30),
    ("Vikram Rao", "vikram.rao@example.com", "ENT", "Ear, nose and throat surgeon.", time(14, 0), time(17, 0), 15),
    ("Divya Krishnan", "divya.krishnan@example.com", "Psychiatry", "Anxiety, depression and counselling.", time(10, 0), time(16, 0), 45),
]


def seed_demo_doctors(db: Session, only_if_empty: bool = True) -> int:
    if only_if_empty and db.query(models.Doctor).count() > 0:
        return 0
    password = os.getenv("DEMO_DOCTOR_PASSWORD") or secrets.token_urlsafe(16)
    hashed = auth.get_password_hash(password)
    created = 0
    for name, email, specialty, bio, start, end, minutes in DEMO_DOCTORS:
        user = db.query(models.User).filter(models.User.email == email).first()
        if not user:
            user = models.User(email=email, hashed_password=hashed, full_name=name, role=models.UserRole.DOCTOR)
            db.add(user)
            db.flush()
        if db.query(models.Doctor).filter(models.Doctor.user_id == user.id).first():
            continue
        db.add(models.Doctor(user_id=user.id, specialty=specialty, bio=bio,
                             slot_duration_minutes=minutes, working_start_time=start, working_end_time=end))
        created += 1
    db.commit()
    return created


if __name__ == "__main__":
    from app.database import SessionLocal

    with SessionLocal() as session:
        print(f"Added {seed_demo_doctors(session, only_if_empty=False)} doctors.")
