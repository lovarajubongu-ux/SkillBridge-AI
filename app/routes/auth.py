from email.message import EmailMessage
import smtplib
from urllib.parse import urlsplit

from email_validator import EmailNotValidError, validate_email
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask import current_app
from flask_login import current_user, login_user, logout_user
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import StudentProfile, User

auth_bp = Blueprint("auth", __name__)
RESET_TOKEN_MAX_AGE = 3600


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    if request.method == "POST":
        minimum_password_length = current_app.config["MIN_PASSWORD_LENGTH"]
        name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip()
        try:
            email = validate_email(email, check_deliverability=False).normalized
        except EmailNotValidError:
            email = ""
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if not name or len(name) > 120 or not email:
            flash("Enter a valid name and email address.", "error")
        elif len(password) < minimum_password_length:
            flash(f"Use a password with at least {minimum_password_length} characters.", "error")
        elif password != confirm:
            flash("The passwords do not match.", "error")
        elif User.query.filter_by(email=email).first():
            flash("An account already exists for that email.", "error")
        else:
            user = User(full_name=name, email=email)
            user.set_password(password)
            user.profile = StudentProfile(
                college_name=request.form.get("college_name", "").strip()[:180],
                branch=request.form.get("branch", "").strip()[:120],
                year_of_study=_parse_year(request.form.get("year_of_study")),
                career_interest=request.form.get("career_interest", "").strip()[:120],
            )
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("An account already exists for that email.", "error")
            else:
                login_user(user)
                flash("Welcome to SkillBridge AI!", "success")
                return redirect(url_for("dashboard.index"))
    return render_template("register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(request.form.get("password", "")):
            login_user(user, remember=request.form.get("remember") == "on")
            next_url = request.args.get("next", "")
            parsed = urlsplit(next_url)
            if next_url and not parsed.scheme and not parsed.netloc and parsed.path.startswith("/") and not parsed.path.startswith("//"):
                return redirect(next_url)
            return redirect(url_for("dashboard.index"))
        flash("Email or password is incorrect.", "error")
    return render_template("login.html")


@auth_bp.post("/logout")
def logout():
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and _mail_is_configured():
            token = _reset_serializer().dumps({"user_id": user.id, "password_hash": user.password_hash})
            reset_url = url_for("auth.reset_password", token=token, _external=True)
            _send_reset_email(user.email, reset_url)
        elif user:
            current_app.logger.warning("Password reset requested but SMTP is not configured.")
        flash("If an account exists for that email, password reset instructions will be sent.", "info")
        return redirect(url_for("auth.login"))
    return render_template("forgot_password.html")


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    user = _load_reset_user(token)
    if user is None:
        flash("That password reset link is invalid or has expired.", "error")
        return redirect(url_for("auth.forgot_password"))
    if request.method == "POST":
        minimum_password_length = current_app.config["MIN_PASSWORD_LENGTH"]
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if len(password) < minimum_password_length:
            flash(f"Use a password with at least {minimum_password_length} characters.", "error")
        elif password != confirm:
            flash("The passwords do not match.", "error")
        else:
            user.set_password(password)
            db.session.commit()
            flash("Your password has been updated. Please sign in.", "success")
            return redirect(url_for("auth.login"))
    return render_template("reset_password.html")


def _reset_serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="skillbridge-password-reset")


def _load_reset_user(token):
    try:
        data = _reset_serializer().loads(token, max_age=RESET_TOKEN_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None
    user = db.session.get(User, data.get("user_id"))
    if user is None or user.password_hash != data.get("password_hash"):
        return None
    return user


def _mail_is_configured():
    return all(current_app.config.get(key) for key in ("SMTP_SERVER", "SMTP_USERNAME", "SMTP_PASSWORD", "MAIL_FROM"))


def _send_reset_email(email, reset_url):
    message = EmailMessage()
    message["Subject"] = "Reset your SkillBridge AI password"
    message["From"] = current_app.config["MAIL_FROM"]
    message["To"] = email
    message.set_content(
        "A password reset was requested for your SkillBridge AI account.\n\n"
        f"Use this link within one hour: {reset_url}\n\n"
        "If you did not request this, you can ignore this email."
    )
    try:
        with smtplib.SMTP(current_app.config["SMTP_SERVER"], current_app.config["SMTP_PORT"], timeout=10) as smtp:
            smtp.starttls()
            smtp.login(current_app.config["SMTP_USERNAME"], current_app.config["SMTP_PASSWORD"])
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException):
        current_app.logger.exception("Password reset email delivery failed")


def _parse_year(value):
    try:
        year = int(value)
        return year if 1 <= year <= 8 else None
    except (TypeError, ValueError):
        return None
