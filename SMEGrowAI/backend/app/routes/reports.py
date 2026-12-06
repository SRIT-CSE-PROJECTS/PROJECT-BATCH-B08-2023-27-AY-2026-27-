from datetime import date, timedelta

from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required

from ..extensions import db
from ..models import Report, utcnow
from ..services.report import generate_report
from .records import compute_analysis, current_business, error

bp = Blueprint("reports", __name__)


def report_json(r, content=True):
    out = {"id": r.id, "as_of_month": r.as_of_month.strftime("%Y-%m"), "source": r.source,
           "created_at": r.created_at.isoformat() + "Z"}
    if content:
        out["content"] = r.content
    return out


@bp.post("/reports")
@jwt_required()
def create_report():
    b, now = current_business(), utcnow()
    recent = (Report.query.filter(Report.business_id == b.id, Report.created_at > now - timedelta(days=1))
              .order_by(Report.created_at.desc()).all())
    if recent and (now - recent[0].created_at).total_seconds() < 30:
        return error("Please wait a few seconds before generating another report", 429)
    if len(recent) >= 10:
        return error("Daily report limit reached (10). Try again tomorrow.", 429)
    analysis = compute_analysis(b)
    if analysis is None:
        return error("Add at least one monthly record first", 400)
    content, source = generate_report(analysis, b.name)
    r = Report(business_id=b.id, source=source, content=content,
               as_of_month=date.fromisoformat(analysis["kpis"]["month"] + "-01"))
    db.session.add(r)
    db.session.commit()
    return jsonify(report_json(r)), 201


@bp.get("/reports")
@jwt_required()
def list_reports():
    rows = (Report.query.filter_by(business_id=current_business().id)
            .order_by(Report.created_at.desc()).limit(50).all())
    return jsonify([report_json(r, content=False) for r in rows])


@bp.get("/reports/<int:report_id>")
@jwt_required()
def get_report(report_id):
    r = Report.query.filter_by(id=report_id, business_id=current_business().id).first()
    return jsonify(report_json(r)) if r else error("Report not found", 404)