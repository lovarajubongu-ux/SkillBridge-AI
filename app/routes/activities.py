from pathlib import Path
from uuid import uuid4

from email_validator import EmailNotValidError, validate_email
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from werkzeug.utils import secure_filename

from app.agents.coordinator import respond
from app.extensions import db
from app.models import (
    CodingProblem, CodingSubmission, InterviewAnswer, InterviewQuestion,
    InterviewSession, ResumeUpload, StudentSkill, User,
)
from app.services.career_catalog import CAREER_SKILLS

activities_bp = Blueprint("activities", __name__)

MODULES = {
    "tutor": ("AI Tutor", "fa-graduation-cap", "Ask questions and learn technical concepts with a personal tutor.", "tutor"),
    "career": ("Career Guidance", "fa-compass", "Explore career paths and get practical next steps.", "career"),
    "coding": ("Coding Practice", "fa-code", "Practice problems and save your solutions. Code is not executed on this server.", "coding"),
    "interview": ("Mock Interview", "fa-comments", "Practice answering interview questions and receive coaching.", "interview"),
    "resume": ("Resume Analyzer", "fa-file-lines", "Upload a PDF resume for actionable improvement suggestions.", "resume"),
    "placement": ("Placement Preparation", "fa-briefcase", "Plan your placement preparation with focused practice.", "placement"),
    "analytics": ("Performance Analytics", "fa-chart-line", "Review the learning and assessment data stored in your account.", "analytics"),
    "settings": ("Account Settings", "fa-gear", "Manage the details associated with your student profile.", "settings"),
}


@activities_bp.get("/<module>")
@login_required
def page(module):
    if module not in MODULES:
        return render_template("error.html", message="That page could not be found."), 404
    title, icon, description, agent = MODULES[module]
    extra = {}
    if module == "coding":
        problems = CodingProblem.query.order_by(CodingProblem.id).all()
        if not problems:
            problems = [CodingProblem(id=0, title="Two Sum", difficulty="beginner",
                description="Given a list of integers and a target, describe an approach to find two values that sum to the target.")]
        extra["problems"] = problems
    elif module == "analytics":
        submissions_count = CodingSubmission.query.filter_by(user_id=current_user.id).count()
        interviews_count = InterviewSession.query.filter_by(user_id=current_user.id).count()
        tracked_skills = StudentSkill.query.filter_by(user_id=current_user.id).all()
        extra["submissions"] = submissions_count
        extra["interviews"] = interviews_count
        extra["skills_count"] = len(tracked_skills)
        extra["analytics"] = {
            "activity_labels": ["Code solutions saved", "Interview sessions"],
            "activity_values": [
                submissions_count,
                interviews_count,
            ],
            "skill_labels": [item.skill.name for item in tracked_skills if item.skill],
            "skill_values": [item.current_level for item in tracked_skills if item.skill],
        }
    elif module == "settings":
        extra["profile"] = current_user.profile
        extra["careers"] = sorted(CAREER_SKILLS)
    return render_template("module.html", title=title, icon=icon, description=description,
                           agent=agent, active=module, **extra)


@activities_bp.post("/settings")
@login_required
def update_settings():
    name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip()
    try:
        normalized_email = validate_email(email, check_deliverability=False).normalized
    except EmailNotValidError:
        normalized_email = ""
    if not name or len(name) > 120 or not normalized_email:
        flash("Enter a valid name and email address.", "error")
        return redirect(url_for("activities.page", module="settings"))
    existing = User.query.filter(User.email == normalized_email, User.id != current_user.id).first()
    if existing:
        flash("That email address is already associated with another account.", "error")
        return redirect(url_for("activities.page", module="settings"))
    profile = current_user.profile
    profile.college_name = request.form.get("college_name", "").strip()[:180]
    profile.branch = request.form.get("branch", "").strip()[:120]
    profile.career_interest = request.form.get("career_interest", "").strip()[:120]
    profile.year_of_study = _parse_study_year(request.form.get("year_of_study"))
    current_user.full_name = name
    current_user.email = normalized_email
    db.session.commit()
    flash("Your profile has been updated.", "success")
    return redirect(url_for("activities.page", module="settings"))


@activities_bp.post("/coding/submit")
@login_required
def save_code():
    language = request.form.get("language", "")
    code = request.form.get("source_code", "")
    if language not in {"Python", "Java", "C"} or not code.strip() or len(code) > 20000:
        flash("Choose a supported language and enter code (up to 20,000 characters).", "error")
    else:
        db.session.add(CodingSubmission(user_id=current_user.id, language=language, source_code=code,
                                        result="Saved. Execution is disabled for security."))
        db.session.commit()
        flash("Solution saved. Code execution is disabled in this demo for security.", "info")
    return redirect(url_for("activities.page", module="coding"))


@activities_bp.route("/interview/start", methods=["POST"])
@login_required
def start_interview():
    kind = request.form.get("interview_type", "technical")
    if kind not in {"technical", "hr", "programming", "project"}:
        flash("Choose a valid interview type.", "error")
        return redirect(url_for("activities.page", module="interview"))
    session = InterviewSession(user_id=current_user.id, interview_type=kind)
    db.session.add(session)
    db.session.flush()
    question_text = {
        "technical": "Explain a technical concept you recently learned and how you applied it.",
        "hr": "Tell me about a challenge you faced and how you handled it.",
        "programming": "How would you approach solving a problem when the input size is very large?",
        "project": "Describe a project you built, the choices you made, and what you would improve.",
    }[kind]
    question = InterviewQuestion(session_id=session.id, prompt=question_text)
    db.session.add(question)
    db.session.commit()
    return render_template("module.html", title="Mock Interview", icon="fa-comments",
        description="Answer the question below, then get coaching feedback.", active="interview",
        interview_session=session, interview_question=question)


@activities_bp.post("/interview/answer/<int:question_id>")
@login_required
def answer_interview(question_id):
    question = InterviewQuestion.query.join(InterviewSession).filter(
        InterviewQuestion.id == question_id,
        InterviewSession.user_id == current_user.id,
    ).first()
    answer_text = request.form.get("answer", "").strip()
    if question is None:
        flash("That interview question was not found.", "error")
        return redirect(url_for("activities.page", module="interview"))
    if not answer_text or len(answer_text) > 5000:
        flash("Enter an answer of up to 5,000 characters.", "error")
        return redirect(url_for("activities.page", module="interview"))
    try:
        feedback, _mode = respond("interview", f"Interview question: {question.prompt}\nStudent answer: {answer_text}")
    except RuntimeError as error:
        flash(str(error), "error")
        return redirect(url_for("activities.page", module="interview"))
    db.session.add(InterviewAnswer(question_id=question.id, user_id=current_user.id,
                                   answer=answer_text, feedback=feedback))
    db.session.commit()
    return render_template("module.html", title="Mock Interview", icon="fa-comments",
        description="Your practice feedback", active="interview", feedback=feedback)


@activities_bp.post("/resume/upload")
@login_required
def upload_resume():
    upload = request.files.get("resume")
    if not upload or not upload.filename:
        flash("Choose a PDF file to upload.", "error")
        return redirect(url_for("activities.page", module="resume"))
    ai_enabled = (
        current_app.config.get("AI_PROVIDER") == "ollama"
        or bool(current_app.config.get("AI_API_KEY"))
    )
    if ai_enabled and request.form.get("ai_consent") != "yes":
        if current_app.config.get("AI_PROVIDER") == "ollama":
            flash("Confirm that you agree to process the extracted resume text locally with Ollama.", "error")
        else:
            flash("Confirm that you want the extracted resume text sent to the configured AI provider.", "error")
        return redirect(url_for("activities.page", module="resume"))
    filename = secure_filename(upload.filename)
    if Path(filename).suffix.lower() != ".pdf":
        flash("Only PDF resumes are supported.", "error")
        return redirect(url_for("activities.page", module="resume"))
    stored_name = f"{current_user.id}-{uuid4().hex}.pdf"
    destination = Path(current_app.config["UPLOAD_FOLDER"]) / stored_name
    try:
        upload.save(destination)
        reader = PdfReader(str(destination))
        text = "\n".join(page.extract_text() or "" for page in reader.pages[:12])[:30000]
        if not text.strip():
            raise ValueError("The PDF contains no extractable text.")
    except (OSError, PdfReadError, ValueError):
        destination.unlink(missing_ok=True)
        current_app.logger.exception("Resume PDF could not be parsed")
        flash("Could not read this PDF. Use a valid text-based PDF and try again.", "error")
        return redirect(url_for("activities.page", module="resume"))
    try:
        analysis, _mode = respond("resume", f"Review this resume text and suggest specific improvements:\n{text}")
    except RuntimeError as error:
        destination.unlink(missing_ok=True)
        flash(str(error), "error")
        return redirect(url_for("activities.page", module="resume"))
    db.session.add(ResumeUpload(user_id=current_user.id, filename=filename,
                                extracted_text=text, analysis=analysis))
    db.session.commit()
    flash("Resume analyzed successfully.", "success")
    return render_template("module.html", title="Resume Analyzer", icon="fa-file-lines",
        description="Your resume analysis", active="resume", analysis=analysis)


def _parse_study_year(value):
    try:
        year = int(value)
        return year if 1 <= year <= 8 else None
    except (TypeError, ValueError):
        return None
