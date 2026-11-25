"""Read-only administrative dashboard, audit and aggregate SQL reports."""
from __future__ import annotations

from .db import unit_of_work


def dashboard(path, now_local):
    with unit_of_work(path) as con:
        counts = {
            name: con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            for name in ("patients", "professionals", "services", "appointments", "appointment_records")
        }
        counts["upcoming"] = con.execute(
            "SELECT COUNT(*) FROM appointments WHERE status='scheduled' AND start_at>=?",
            (now_local,),
        ).fetchone()[0]
        recent = [
            dict(row) for row in con.execute(
                """SELECT a.id,a.start_at,a.status,
                          p.first_name || ' ' || p.last_name AS patient,
                          h.full_name AS professional,s.name AS service
                   FROM appointments a
                   JOIN patients p ON p.id=a.patient_id
                   JOIN professionals h ON h.id=a.professional_id
                   JOIN services s ON s.id=a.service_id
                   ORDER BY a.start_at DESC,a.id DESC LIMIT 8"""
            )
        ]
        return counts, recent


def operational_reports(path):
    with unit_of_work(path) as con:
        by_service = [
            dict(row) for row in con.execute(
                """SELECT s.name service,COUNT(a.id) appointments,
                        SUM(CASE WHEN a.status='completed' THEN 1 ELSE 0 END) completed,
                        SUM(CASE WHEN a.status='cancelled' THEN 1 ELSE 0 END) cancelled,
                        ROUND(AVG(CASE WHEN a.status!='cancelled'
                            THEN (julianday(replace(a.end_at,'T',' ')) -
                                  julianday(replace(a.start_at,'T',' ')))*1440 END),1) avg_minutes
                   FROM services s LEFT JOIN appointments a ON a.service_id=s.id
                   GROUP BY s.id ORDER BY appointments DESC,s.name"""
            )
        ]
        by_professional = [
            dict(row) for row in con.execute(
                """SELECT h.full_name professional,COUNT(a.id) appointments,
                          MIN(a.start_at) first_appointment,
                          MAX(a.start_at) last_appointment
                   FROM professionals h LEFT JOIN appointments a ON a.professional_id=h.id
                   GROUP BY h.id HAVING COUNT(a.id)>0 ORDER BY appointments DESC"""
            )
        ]
        by_status = [
            dict(row) for row in con.execute(
                "SELECT status,COUNT(*) total FROM appointments "
                "GROUP BY status ORDER BY total DESC,status"
            )
        ]
        return {
            "by_service": by_service, "by_professional": by_professional,
            "by_status": by_status,
        }


def audit_history(path, limit=100):
    with unit_of_work(path) as con:
        return [
            dict(row) for row in con.execute(
                """SELECT l.id,l.logged_at,l.action,l.entity,l.entity_id,
                          COALESCE(u.username,'system') actor
                   FROM audit_log l LEFT JOIN users u ON u.id=l.user_id
                   ORDER BY l.id DESC LIMIT ?""",
                (min(max(int(limit), 1), 1000),),
            )
        ]


def list_outcomes(path, limit=200):
    """Administrative appointment outcomes."""
    with unit_of_work(path) as con:
        return [
            dict(row) for row in con.execute(
                "SELECT * FROM appointment_records ORDER BY id DESC LIMIT ?",
                (min(max(int(limit), 1), 1000),),
            )
        ]


def outcome_by_id(path, record_id):
    with unit_of_work(path) as con:
        row = con.execute(
            "SELECT * FROM appointment_records WHERE id=?", (record_id,)
        ).fetchone()
        return dict(row) if row else None
