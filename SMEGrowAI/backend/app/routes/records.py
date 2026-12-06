import math
from datetime import date, datetime

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from ..extensions import db
from ..models import MonthlyRecord, User
from ..services.analysis import analyze

bp = Blueprint("records", __name__)


def error(message, code=400):
    return jsonify(error=message), code


def current_business():
    """The business of the logged-in user. Every query below is scoped to it."""
    user = db.session.get(User, int(get_jwt_identity()))
    return user.business


def parse_month(value):
    try:
        d = datetime.strptime(str(value)[:7], "%Y-%m").date()
    except ValueError:
        raise ValueError("month must look like 2026-01")
    today = date.today()
    if (d.year, d.month) > (today.year, today.month):
        raise ValueError("month cannot be in the future")
    return d


def parse_number(data, key, integer=False):
    try:
        v = float(data.get(key))
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a number")
    if not math.isfinite(v) or v < 0 or v > 1e12:
        raise ValueError(f"{key} must be between 0 and 1,000,000,000,000")
    if integer and v != int(v):
        raise ValueError(f"{key} must be a whole number")
    return int(v) if integer else round(v, 2)


def record_json(r):
    rev, exp = float(r.revenue), float(r.expenses)
    return {"id": r.id, "month": r.month.strftime("%Y-%m"), "revenue": rev,
            "expenses": exp, "customers": r.customers, "profit": round(rev - exp, 2)}


def business_json(b):
    num = lambda v: float(v) if v is not None else None
    return {"id": b.id, "name": b.name, "business_type": b.business_type,
            "baseline_revenue": num(b.baseline_revenue), "baseline_expenses": num(b.baseline_expenses),
            "baseline_customers": b.baseline_customers, "target_revenue": num(b.target_revenue)}


# ---------- business profile, baselines and target ----------
@bp.get("/business")
@jwt_required()
def get_business():
    return jsonify(business_json(current_business()))


@bp.put("/business")
@jwt_required()
def update_business():
    b, data = current_business(), request.get_json(silent=True) or {}
    try:
        if "name" in data:
            name = (data["name"] or "").strip()
            if not name:
                raise ValueError("name cannot be empty")
            b.name = name
        if "business_type" in data:
            b.business_type = data["business_type"] or None
        for key in ("baseline_revenue", "baseline_expenses", "target_revenue"):
            if key in data:
                setattr(b, key, None if data[key] is None else parse_number(data, key))
        if "baseline_customers" in data:
            b.baseline_customers = (None if data["baseline_customers"] is None
                                    else parse_number(data, "baseline_customers", integer=True))
    except ValueError as e:
        db.session.rollback()
        return error(str(e))
    db.session.commit()
    return jsonify(business_json(b))


# ---------- monthly records ----------
@bp.get("/records")
@jwt_required()
def list_records():
    return jsonify([record_json(r) for r in current_business().records])


@bp.post("/records")
@jwt_required()
def create_record():
    b, data = current_business(), request.get_json(silent=True) or {}
    try:
        month = parse_month(data.get("month"))
        revenue = parse_number(data, "revenue")
        expenses = parse_number(data, "expenses")
        customers = parse_number(data, "customers", integer=True)
    except ValueError as e:
        return error(str(e))
    if MonthlyRecord.query.filter_by(business_id=b.id, month=month).first():
        return error("A record for this month already exists. Edit it instead.", 409)
    r = MonthlyRecord(business_id=b.id, month=month, revenue=revenue,
                      expenses=expenses, customers=customers)
    db.session.add(r)
    db.session.commit()
    return jsonify(record_json(r)), 201


def own_record(record_id):
    """Look a record up only inside the logged-in owner's business."""
    return MonthlyRecord.query.filter_by(id=record_id, business_id=current_business().id).first()


@bp.put("/records/<int:record_id>")
@jwt_required()
def update_record(record_id):
    r, data = own_record(record_id), request.get_json(silent=True) or {}
    if not r:
        return error("Record not found", 404)        # 404, not 403: don't reveal it exists
    try:
        for key in ("revenue", "expenses"):
            if key in data:
                setattr(r, key, parse_number(data, key))
        if "customers" in data:
            r.customers = parse_number(data, "customers", integer=True)
    except ValueError as e:
        db.session.rollback()
        return error(str(e))
    db.session.commit()
    return jsonify(record_json(r))


@bp.delete("/records/<int:record_id>")
@jwt_required()
def delete_record(record_id):
    r = own_record(record_id)
    if not r:
        return error("Record not found", 404)
    db.session.delete(r)
    db.session.commit()
    return "", 204


# ---------- analysis ----------
def month_number(d):
    return d.year * 12 + d.month


def latest_run(records):
    """The most recent unbroken stretch of consecutive months."""
    run = []
    for r in reversed(records):
        if run and month_number(r.month) != month_number(run[-1].month) - 1:
            break
        run.append(r)
    return list(reversed(run))


def compute_analysis(b):
    """Run the analysis engine on a business's latest unbroken run of months (None if there are no records)."""
    run = latest_run(b.records)
    if not run:
        return None
    payload = [{"month": r.month.strftime("%Y-%m"), "revenue": float(r.revenue),
                "expenses": float(r.expenses), "customers": r.customers} for r in run]
    targets = {"monthly_revenue": float(b.target_revenue)} if b.target_revenue else None
    notice = None
    try:
        result = analyze(payload, targets)
    except ValueError as e:                      # e.g. a month with zero revenue
        notice = str(e)
        result = analyze(payload, targets, force_basic=True)
    if notice:
        result["notice"] = notice + ". Showing basic insights instead."
    if len(run) < len(b.records):
        result["gap_notice"] = (f"Analysis uses the latest unbroken run of {len(run)} months "
                                f"(from {run[0].month:%Y-%m}); earlier records are separated by a missing month.")
    return result


@bp.get("/analysis")
@jwt_required()
def analysis():
    result = compute_analysis(current_business())
    if result is None:
        return jsonify(mode="empty", message="Add your first monthly record to see your analysis.")
    return jsonify(result)