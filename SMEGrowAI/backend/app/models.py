from .extensions import db
from datetime import datetime, timezone


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())
    business = db.relationship("Business", back_populates="user", uselist=False,
                               cascade="all, delete-orphan")


class Business(db.Model):
    __tablename__ = "businesses"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    business_type = db.Column(db.String(60))
    baseline_revenue = db.Column(db.Numeric(14, 2))      # owner-defined starting values
    baseline_expenses = db.Column(db.Numeric(14, 2))
    baseline_customers = db.Column(db.Integer)
    target_revenue = db.Column(db.Numeric(14, 2))         # owner-defined monthly target
    created_at = db.Column(db.DateTime, server_default=db.func.now())
    user = db.relationship("User", back_populates="business")
    records = db.relationship("MonthlyRecord", back_populates="business",
                              cascade="all, delete-orphan", order_by="MonthlyRecord.month")


class MonthlyRecord(db.Model):
    __tablename__ = "monthly_records"
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False, index=True)
    month = db.Column(db.Date, nullable=False)            # always the 1st of the month
    revenue = db.Column(db.Numeric(14, 2), nullable=False)
    expenses = db.Column(db.Numeric(14, 2), nullable=False)
    customers = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())
    updated_at = db.Column(db.DateTime, server_default=db.func.now(), onupdate=db.func.now())
    business = db.relationship("Business", back_populates="records")
    __table_args__ = (db.UniqueConstraint("business_id", "month", name="uq_business_month"),)


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Report(db.Model):
    __tablename__ = "reports"
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey("businesses.id"), nullable=False, index=True)
    as_of_month = db.Column(db.Date)                    # latest month the report covers
    source = db.Column(db.String(20), nullable=False)   # "gemini" or "template"
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)