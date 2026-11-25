"""FastAPI presentation layer for the synthetic Riverside administration demo.

Routes delegate validation, writes and booking rules to the existing services.
No public deployment or real patient-data usage is supported.
"""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import time
from urllib.parse import parse_qs, quote

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from .appointments import AppointmentError, AppointmentService, clinic_now
from .auth import active_user_by_id, check_password, user_by_name
from .db import DEFAULT_DATABASE
from .records_service import RecordError, RecordsService
from .repository import Repository, EDITABLE
from .reports import audit_history, dashboard, operational_reports

ROOT = Path(__file__).resolve().parents[1]
templates = Jinja2Templates(directory=str(ROOT / "templates"))

META = {
    "patients": (
        "Patients",
        (("patient_code", "Code", "text"), ("first_name", "First name", "text"),
         ("last_name", "Last name", "text"), ("email", "Email", "email"),
         ("phone", "Phone", "tel"), ("date_of_birth", "Date of birth", "date"),
         ("active", "Active", "yesno")),
        ("patient_code", "first_name", "last_name", "email", "phone", "registered_on", "active"),
    ),
    "professionals": (
        "Professionals",
        (("staff_code", "Staff code", "text"), ("full_name", "Full name", "text"),
         ("role", "Professional role", "text"), ("specialism", "Specialism", "text"),
         ("active", "Active", "yesno")),
        ("staff_code", "full_name", "role", "specialism", "active"),
    ),
    "services": (
        "Services",
        (("service_code", "Service code", "text"), ("name", "Service name", "text"),
         ("duration_minutes", "Duration", "duration"),
         ("description", "Description", "textarea"), ("active", "Active", "yesno")),
        ("service_code", "name", "duration_minutes", "active"),
    ),
    "appointments": (
        "Appointments",
        (("patient_id", "Patient", "patients"),
         ("professional_id", "Professional", "professionals"),
         ("service_id", "Service", "services"),
         ("start_at", "Appointment time", "datetime-local"),
         ("status", "Status", "status")),
        ("id", "patient_id", "professional_id", "service_id", "start_at", "end_at", "status"),
    ),
    "appointment_records": (
        "Appointment records",
        (("appointment_id", "Completed appointment", "completed_appointments"),
         ("outcome", "Outcome", "text"),
         ("administrative_notes", "Administrative notes", "textarea"),
         ("follow_up_date", "Follow-up date", "date")),
        ("id", "appointment_id", "outcome", "follow_up_date"),
    ),
}

ADMIN_ONLY = {"professionals", "services"}


def create_app(db_path=DEFAULT_DATABASE, secret_key=None, clock=None):
    db_path = Path(db_path)
    repo = Repository(db_path)
    records = RecordsService(repo)
    appointments = AppointmentService(db_path, clock=clock)
    app = FastAPI(
        title="Riverside Medical Centre - local synthetic-data demonstration",
        docs_url=None, redoc_url=None, openapi_url=None,
    )
    app.add_middleware(
        SessionMiddleware,
        secret_key=secret_key or os.getenv("RIVERSIDE_SESSION_SECRET") or secrets.token_urlsafe(48),
        https_only=os.getenv("RIVERSIDE_HTTPS", "0") == "1",
        same_site="strict", max_age=3600,
    )
    app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
    failures = {}

    def user_for(request):
        uid = request.session.get("uid")
        return active_user_by_id(db_path, uid) if uid else None

    def context(request, **details):
        request.session.setdefault("csrf", secrets.token_urlsafe(32))
        return {
            "request": request,
            "user": user_for(request),
            "csrf": request.session["csrf"],
            "nav": META,
            "message": request.query_params.get("message", "")[:200],
            "page_error": request.query_params.get("error", "")[:200],
            **details,
        }

    def render(request, file, status_code=200, **details):
        return templates.TemplateResponse(
            request, file, context(request, **details), status_code=status_code
        )

    def require_user(request, admin=False):
        user = user_for(request)
        if user is None:
            return None, RedirectResponse("/login", status_code=303)
        if admin and user["role"] != "admin":
            return user, PlainTextResponse("Administrator access required", status_code=403)
        return user, None

    async def read_form(request):
        content_type = request.headers.get("content-type", "").split(";", 1)[0]
        if content_type != "application/x-www-form-urlencoded":
            raise RecordError("Invalid form type")
        raw = await request.body()
        if len(raw) > 16_384:
            raise RecordError("Form too large")
        try:
            decoded = parse_qs(raw.decode("utf-8"), keep_blank_values=True, max_num_fields=60)
        except (ValueError, UnicodeDecodeError) as exc:
            raise RecordError("Unable to read form") from exc
        return {key: values[-1] for key, values in decoded.items()}

    def csrf_check(request, values):
        token = request.session.get("csrf")
        if not token or not secrets.compare_digest(token, values.get("_csrf", "")):
            raise RecordError("Invalid form token. Reload the page and try again")

    def choices(editing=None):
        result = {}
        people = repo.list("patients", limit=1000)
        staff = repo.list("professionals", limit=1000)
        services = repo.list("services", limit=1000)
        for key, rows, label in (
            ("patients", people, lambda v: f"{v['patient_code']} - {v['first_name']} {v['last_name']}"),
            ("professionals", staff, lambda v: f"{v['staff_code']} - {v['full_name']}"),
            ("services", services, lambda v: f"{v['name']} ({v['duration_minutes']} min)"),
        ):
            field = {"patients": "patient_id", "professionals": "professional_id",
                     "services": "service_id"}[key]
            result[key] = [
                (str(row["id"]), label(row))
                for row in reversed(rows)
                if row["active"] or (editing and editing.get(field) == row["id"])
            ]
        from .reports import list_outcomes
        existing = {r["appointment_id"] for r in list_outcomes(db_path, limit=1000)}
        result["completed_appointments"] = [
            (str(row["id"]), f"#{row['id']} - {row['start_at']}")
            for row in reversed(appointments.list(status="completed", limit=1000))
            if row["id"] not in existing or (editing and editing.get("appointment_id") == row["id"])
        ]
        return result

    def labels_for(entity, rows):
        if entity not in ("appointments", "appointment_records"):
            return rows
        people = {r["id"]: f"{r['first_name']} {r['last_name']}"
                  for r in repo.list("patients", limit=1000)}
        staff = {r["id"]: r["full_name"] for r in repo.list("professionals", limit=1000)}
        services = {r["id"]: r["name"] for r in repo.list("services", limit=1000)}
        result = []
        for row in rows:
            item = dict(row)
            if entity == "appointments":
                item["patient_id"] = people.get(item["patient_id"], item["patient_id"])
                item["professional_id"] = staff.get(item["professional_id"], item["professional_id"])
                item["service_id"] = services.get(item["service_id"], item["service_id"])
            else:
                item["appointment_id"] = f"Appointment #{item['appointment_id']}"
            result.append(item)
        return result

    def get_record(entity, identifier):
        if entity in EDITABLE:
            return repo.get(entity, identifier)
        if entity == "appointments":
            return appointments.get(identifier)
        if entity == "appointment_records":
            from .reports import outcome_by_id
            return outcome_by_id(db_path, identifier)
        return None

    def list_records_data(entity, search=""):
        if entity in EDITABLE:
            return repo.list(entity, search=search)
        if entity == "appointments":
            # In the web interface, search is a text filter, not an SQL expression.
            rows = appointments.list(limit=1000)
            return [r for r in rows if search.lower() in (r["start_at"] + " " + r["status"]).lower()][:200]
        from .reports import list_outcomes
        rows = list_outcomes(db_path, limit=1000)
        return [r for r in rows if search.lower() in (
            r["outcome"] + " " + (r["administrative_notes"] or "")
        ).lower()][:200]

    def data_only(entity, posted):
        allowed = (
            set(EDITABLE[entity]) if entity in EDITABLE else
            {"patient_id", "professional_id", "service_id", "start_at", "status"}
            if entity == "appointments" else
            {"appointment_id", "outcome", "administrative_notes", "follow_up_date"}
        )
        unexpected = set(posted) - allowed - {"_csrf"}
        if unexpected:
            raise RecordError("Unexpected form field: " + ", ".join(sorted(unexpected)))
        return {key: value for key, value in posted.items() if key != "_csrf"}

    def save_entity(entity, values, identifier, actor_id):
        payload = data_only(entity, values)
        if entity in EDITABLE:
            return records.save(entity, payload, identifier, actor_id)
        if entity == "appointments":
            status = payload.get("status", "scheduled")
            if identifier is None:
                if status != "scheduled":
                    raise AppointmentError("New appointments must be scheduled")
                return appointments.book(
                    payload.get("patient_id"), payload.get("professional_id"),
                    payload.get("service_id"), payload.get("start_at"), actor_id,
                )
            before = appointments.get(identifier)
            if not before:
                raise AppointmentError("Appointment not found")
            if str(payload.get("patient_id")) != str(before["patient_id"]):
                raise AppointmentError("Patient reassignment is not supported")
            requested_status = status
            keys = ("professional_id", "service_id", "start_at")
            changed = any(str(payload.get(k)) != str(before[k]) for k in keys)
            if requested_status != before["status"]:
                if changed:
                    raise AppointmentError("Rescheduling and status change must be separate actions")
                appointments.set_status(identifier, requested_status, actor_id)
            elif changed:
                appointments.reschedule(
                    identifier, payload.get("start_at"),
                    professional_id=payload.get("professional_id"),
                    service_id=payload.get("service_id"), actor_id=actor_id,
                )
            return identifier
        if identifier is None:
            return appointments.record_outcome(
                payload.get("appointment_id"), payload.get("outcome"),
                payload.get("administrative_notes", ""),
                payload.get("follow_up_date"), actor_id,
            )
        previous = get_record("appointment_records", identifier)
        if not previous:
            raise AppointmentError("Outcome record not found")
        if str(payload.get("appointment_id")) != str(previous["appointment_id"]):
            raise AppointmentError("The linked appointment cannot be changed")
        appointments.update_outcome(
            previous["appointment_id"], payload.get("outcome"),
            payload.get("administrative_notes", ""),
            payload.get("follow_up_date"), actor_id,
        )
        return identifier

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self'; "
            "script-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/", response_class=HTMLResponse)
    async def home(request: Request):
        user, denied = require_user(request)
        if denied: return denied
        counts, recent = dashboard(db_path, clinic_now().strftime("%Y-%m-%dT%H:%M"))
        return render(request, "dashboard.html", counts=counts, recent=recent)

    @app.get("/login", response_class=HTMLResponse)
    async def login_page(request: Request):
        if user_for(request):
            return RedirectResponse("/", status_code=303)
        return render(request, "login.html", error=None)

    @app.post("/login")
    async def login(request: Request):
        try:
            form = await read_form(request)
            csrf_check(request, form)
        except RecordError as exc:
            return render(request, "login.html", error=str(exc), status_code=400)
        username = form.get("username", "")[:60]
        key = request.client.host if request.client else "local"
        now = time.monotonic()
        failures[key] = [stamp for stamp in failures.get(key, []) if now - stamp < 600]
        if len(failures[key]) >= 8:
            return render(request, "login.html", error="Too many attempts", status_code=429)
        account = user_by_name(db_path, username)
        if not account or not account["active"] or not check_password(
            form.get("password", ""), account["password_hash"]
        ):
            failures[key].append(now)
            return render(request, "login.html", error="Invalid username or password", status_code=401)
        failures.pop(key, None)
        request.session.clear()
        request.session["uid"] = account["id"]
        request.session["csrf"] = secrets.token_urlsafe(32)
        return RedirectResponse("/", status_code=303)

    @app.post("/logout")
    async def logout(request: Request):
        user, denied = require_user(request)
        if denied: return denied
        try:
            csrf_check(request, await read_form(request))
        except RecordError as exc:
            return PlainTextResponse(str(exc), status_code=403)
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    @app.get("/records/{entity}", response_class=HTMLResponse)
    async def record_list(request: Request, entity: str):
        if entity not in META:
            return PlainTextResponse("Not found", status_code=404)
        user, denied = require_user(request, admin=entity in ADMIN_ONLY)
        if denied: return denied
        search = request.query_params.get("search", "")[:80]
        rows = labels_for(entity, list_records_data(entity, search))
        title, fields, columns = META[entity]
        return render(
            request, "list.html", entity=entity, title=title, columns=columns,
            rows=rows, search=search, can_delete=entity in EDITABLE,
        )

    @app.get("/records/{entity}/new", response_class=HTMLResponse)
    async def record_new_page(request: Request, entity: str):
        if entity not in META:
            return PlainTextResponse("Not found", status_code=404)
        user, denied = require_user(request, admin=entity in ADMIN_ONLY)
        if denied: return denied
        title, fields, _ = META[entity]
        return render(request, "form.html", entity=entity, title=title, fields=fields,
                      values={}, identifier=None, options=choices(), error=None)

    @app.post("/records/{entity}/new")
    async def record_new(request: Request, entity: str):
        if entity not in META:
            return PlainTextResponse("Not found", status_code=404)
        user, denied = require_user(request, admin=entity in ADMIN_ONLY)
        if denied: return denied
        values = {}
        try:
            values = await read_form(request)
            csrf_check(request, values)
            save_entity(entity, values, None, user["id"])
        except (RecordError, AppointmentError, ValueError) as exc:
            title, fields, _ = META[entity]
            return render(
                request, "form.html", entity=entity, title=title, fields=fields,
                values=values, identifier=None, options=choices(),
                error=str(exc), status_code=400,
            )
        return RedirectResponse(f"/records/{entity}?message={quote('Record created')}", status_code=303)

    @app.get("/records/{entity}/{identifier}/edit", response_class=HTMLResponse)
    async def record_edit_page(request: Request, entity: str, identifier: int):
        if entity not in META:
            return PlainTextResponse("Not found", status_code=404)
        user, denied = require_user(request, admin=entity in ADMIN_ONLY)
        if denied: return denied
        record = get_record(entity, identifier)
        if record is None:
            return PlainTextResponse("Record not found", status_code=404)
        title, fields, _ = META[entity]
        return render(request, "form.html", entity=entity, title=title, fields=fields,
                      values=record, identifier=identifier, options=choices(record),
                      error=None)

    @app.post("/records/{entity}/{identifier}/edit")
    async def record_edit(request: Request, entity: str, identifier: int):
        if entity not in META:
            return PlainTextResponse("Not found", status_code=404)
        user, denied = require_user(request, admin=entity in ADMIN_ONLY)
        if denied: return denied
        old = get_record(entity, identifier)
        if old is None:
            return PlainTextResponse("Record not found", status_code=404)
        values = {}
        try:
            values = await read_form(request)
            csrf_check(request, values)
            save_entity(entity, values, identifier, user["id"])
        except (RecordError, AppointmentError, ValueError) as exc:
            title, fields, _ = META[entity]
            return render(
                request, "form.html", entity=entity, title=title, fields=fields,
                values=values or old, identifier=identifier, options=choices(old),
                error=str(exc), status_code=400,
            )
        return RedirectResponse(f"/records/{entity}?message={quote('Record updated')}", status_code=303)

    @app.get("/records/{entity}/{identifier}/delete", response_class=HTMLResponse)
    async def record_delete_page(request: Request, entity: str, identifier: int):
        if entity not in EDITABLE:
            return PlainTextResponse("Not found", status_code=404)
        user, denied = require_user(request, admin=entity in ADMIN_ONLY)
        if denied: return denied
        record = repo.get(entity, identifier)
        if record is None:
            return PlainTextResponse("Record not found", status_code=404)
        return render(request, "confirm_delete.html", entity=entity, identifier=identifier,
                      title=META[entity][0], record=record)

    @app.post("/records/{entity}/{identifier}/delete")
    async def record_delete(request: Request, entity: str, identifier: int):
        if entity not in EDITABLE:
            return PlainTextResponse("Not found", status_code=404)
        user, denied = require_user(request, admin=entity in ADMIN_ONLY)
        if denied: return denied
        try:
            csrf_check(request, await read_form(request))
            records.remove(entity, identifier, user["id"])
        except (RecordError, ValueError) as exc:
            return RedirectResponse(
                f"/records/{entity}?error={quote(str(exc))}", status_code=303
            )
        return RedirectResponse(f"/records/{entity}?message=Record%20deleted", status_code=303)

    @app.get("/reports", response_class=HTMLResponse)
    async def reports_page(request: Request):
        user, denied = require_user(request)
        if denied: return denied
        return render(request, "reports.html", stats=operational_reports(db_path))

    @app.get("/availability", response_class=HTMLResponse)
    async def availability_page(request: Request):
        user, denied = require_user(request)
        if denied: return denied
        params = request.query_params
        result, error = [], None
        date_value = params.get("date", "")
        staff_id = params.get("professional", "")
        service_id = params.get("service", "")
        if date_value or staff_id or service_id:
            try:
                result = appointments.availability(staff_id, service_id, date_value)
            except AppointmentError as exc:
                error = str(exc)
        return render(
            request, "availability.html",
            date_value=date_value, professional=staff_id, service=service_id,
            choices=choices(), available=result, error=error,
        )

    @app.get("/audit", response_class=HTMLResponse)
    async def audit_page(request: Request):
        user, denied = require_user(request, admin=True)
        if denied: return denied
        return render(request, "audit.html", rows=audit_history(db_path))

    return app


app = create_app()
