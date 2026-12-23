from pathlib import Path
from uuid import uuid4

from flask import current_app
from flask_login import current_user
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.utils import secure_filename

from app.agents.coordinator import respond
from app.extensions import db
from app.models import ResumeUpload


def analyze_resume_upload(upload, job_description=""):
    filename = secure_filename(upload.filename or "")
    if not filename or Path(filename).suffix.lower() != ".pdf":
        raise ValueError("Only PDF resumes are supported.")
    if not isinstance(job_description, str) or len(job_description) > 8000:
        raise ValueError("The job description must be text no longer than 8,000 characters.")

    destination = Path(current_app.config["UPLOAD_FOLDER"]) / (
        f"{current_user.id}-{uuid4().hex}.pdf"
    )
    try:
        upload.save(destination)
        with destination.open("rb") as file:
            if file.read(5) != b"%PDF-":
                raise ValueError("This file is not a valid PDF.")
        reader = PdfReader(str(destination))
        text = "\n".join(page.extract_text() or "" for page in reader.pages[:12])[:30000]
        if not text.strip():
            raise ValueError("The PDF contains no extractable text.")
    except (OSError, PdfReadError, ValueError):
        destination.unlink(missing_ok=True)
        raise ValueError("Could not read this PDF. Use a valid text-based PDF and try again.")

    request_text = f"Review this resume text and suggest specific improvements:\n{text}"
    if job_description.strip():
        request_text += f"\n\nCompare it with this job description:\n{job_description.strip()}"
    try:
        analysis, _mode = respond("resume", request_text)
    except RuntimeError:
        destination.unlink(missing_ok=True)
        raise
    record = ResumeUpload(
        user_id=current_user.id,
        filename=filename,
        extracted_text=text,
        analysis=analysis,
    )
    db.session.add(record)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        destination.unlink(missing_ok=True)
        raise
    return analysis
