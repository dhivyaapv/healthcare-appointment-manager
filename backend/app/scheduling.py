"""Slot generation: each doctor's own hours + slot length, minus lunch, booked slots, leave and past times."""
import os
from datetime import date as date_type, datetime, time, timedelta
from typing import List

from sqlalchemy.orm import Session

from app import models

LUNCH_START, LUNCH_END = time(13, 0), time(14, 0)
# Server runs in UTC on Render; India is UTC+5:30. Override with TZ_OFFSET_MINUTES if needed.
TZ_OFFSET_MINUTES = int(os.getenv("TZ_OFFSET_MINUTES", "330"))


def local_now() -> datetime:
    return datetime.utcnow() + timedelta(minutes=TZ_OFFSET_MINUTES)


def generate_slot_times(start: time, end: time, minutes: int) -> List[time]:
    step = timedelta(minutes=max(minutes or 30, 5))
    cur = datetime.combine(date_type.today(), start)
    stop = datetime.combine(date_type.today(), end)
    out = []
    while cur + step <= stop:
        slot_start, slot_end = cur.time(), (cur + step).time()
        overlaps_lunch = slot_start < LUNCH_END and slot_end > LUNCH_START
        if not overlaps_lunch:
            out.append(slot_start)
        cur += step
    return out


def compute_slots(db: Session, doctor: models.Doctor, day: date_type) -> List[dict]:
    on_leave = (
        db.query(models.DoctorLeave)
        .filter(models.DoctorLeave.doctor_id == doctor.id, models.DoctorLeave.leave_date == day)
        .first()
        is not None
    )
    day_start, day_end = datetime.combine(day, time.min), datetime.combine(day, time.max)
    booked = {
        a.appointment_time.strftime("%H:%M")
        for a in db.query(models.Appointment).filter(
            models.Appointment.doctor_id == doctor.id,
            models.Appointment.appointment_time >= day_start,
            models.Appointment.appointment_time <= day_end,
            models.Appointment.status != "cancelled",
        )
    }
    now = local_now()
    slots = []
    for t in generate_slot_times(doctor.working_start_time, doctor.working_end_time, doctor.slot_duration_minutes):
        key = t.strftime("%H:%M")
        reason = None
        if on_leave:
            reason = "doctor on leave"
        elif key in booked:
            reason = "booked"
        elif datetime.combine(day, t) <= now:
            reason = "past"
        slots.append({
            "time": key,
            "label": datetime.combine(day, t).strftime("%I:%M %p"),
            "available": reason is None,
            "reason": reason,
        })
    return slots
