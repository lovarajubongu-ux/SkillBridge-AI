from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db, limiter
from app.models import CareerPath, LearningProgress, LearningRoadmap, RoadmapTopic, Skill, StudentSkill
from app.routes.ai import _parse_roadmap, _respond_and_save
from app.services.career_catalog import CAREER_SKILLS

learning_bp = Blueprint("learning", __name__)


@learning_bp.route("/skills", methods=["GET", "POST"])
@login_required
def skills():
    if request.method == "POST":
        career = request.form.get("career", "").strip()
        if career not in CAREER_SKILLS:
            flash("Choose a supported career path.", "error")
        else:
            _ensure_career_path(career)
            db.session.commit()
            return redirect(url_for("learning.skills", career=career))
    career = request.args.get("career") or (current_user.profile.career_interest if current_user.profile else "")
    required = CAREER_SKILLS.get(career, [])
    existing = {row.skill.name: row.current_level for row in StudentSkill.query.filter_by(user_id=current_user.id).all()}
    skill_rows = [{"name": name, "current": existing.get(name, 0), "required": 70} for name in required]
    readiness = round(
        sum(min(item["current"], item["required"]) for item in skill_rows)
        / sum(item["required"] for item in skill_rows) * 100
    ) if skill_rows else 0
    return render_template("module.html", title="Skill Gap Analysis", icon="fa-bullseye",
        description="Understand your strengths, uncover skill gaps, and focus your practice.",
        skills=skill_rows, career=career, careers=sorted(CAREER_SKILLS), readiness=readiness,
        active="skills", agent="skills")


@learning_bp.post("/skills/update")
@login_required
def update_skill():
    name = request.form.get("skill", "").strip()[:100]
    try:
        level = int(request.form.get("level", ""))
    except ValueError:
        level = -1
    if not name or not 0 <= level <= 100:
        flash("Enter a valid skill and a level from 0 to 100.", "error")
        return redirect(url_for("learning.skills"))
    skill = Skill.query.filter_by(name=name).first()
    if skill is None:
        skill = Skill(name=name, category="Technical")
        db.session.add(skill)
        db.session.flush()
    record = StudentSkill.query.filter_by(user_id=current_user.id, skill_id=skill.id).first()
    if record is None:
        record = StudentSkill(user_id=current_user.id, skill_id=skill.id)
        db.session.add(record)
    record.current_level = level
    db.session.commit()
    flash("Your skill level has been saved.", "success")
    return redirect(url_for("learning.skills"))


@learning_bp.route("/roadmap", methods=["GET", "POST"])
@login_required
@limiter.limit("10 per hour", methods=["POST"])
def roadmap():
    if request.method == "POST":
        title = request.form.get("title", "Full Stack Developer").strip()[:160]
        if not title:
            flash("Enter a roadmap title.", "error")
        else:
            try:
                message = (
                    f"Create a personalized learning roadmap for {title}. "
                    "Return only valid JSON with this shape: "
                    '{"title":"...","topics":[{"title":"...","description":"..."}]}. '
                    "Include 5 to 10 ordered topics, from foundational to advanced."
                )
                result = _respond_and_save("roadmap", message)
                roadmap_data = _parse_roadmap(result["answer"])
            except RuntimeError as error:
                flash(str(error), "error")
            except ValueError as error:
                flash(str(error), "error")
            else:
                roadmap = LearningRoadmap(
                    user_id=current_user.id,
                    title=roadmap_data["title"],
                )
                roadmap.topics = [
                    RoadmapTopic(
                        title=item["title"],
                        description=item["description"],
                        position=index,
                    )
                    for index, item in enumerate(roadmap_data["topics"], 1)
                ]
                db.session.add(roadmap)
                try:
                    db.session.commit()
                except SQLAlchemyError:
                    db.session.rollback()
                    current_app.logger.exception("Generated roadmap could not be saved")
                    flash("Your roadmap could not be saved. Please try again.", "error")
                    return redirect(url_for("learning.roadmap"))
                flash("Your AI learning roadmap is ready.", "success")
        return redirect(url_for("learning.roadmap"))
    roadmaps = LearningRoadmap.query.filter_by(user_id=current_user.id).order_by(LearningRoadmap.created_at.desc()).all()
    selected = roadmaps[0] if roadmaps else None
    progress = {}
    if selected:
        records = LearningProgress.query.filter_by(user_id=current_user.id).all()
        progress = {record.topic_id: record.completed for record in records}
    return render_template("module.html", title="Learning Roadmap", icon="fa-route",
        description="A clear path from your current skills to your next career milestone.",
        roadmap=selected, progress=progress, roadmaps=roadmaps, active="roadmap", agent="roadmap")


@learning_bp.post("/roadmap/topics/<int:topic_id>/toggle")
@login_required
def toggle_topic(topic_id):
    topic = db.session.get(RoadmapTopic, topic_id)
    if topic is None or topic.roadmap.user_id != current_user.id:
        return jsonify(error="not_found"), 404
    record = LearningProgress.query.filter_by(user_id=current_user.id, topic_id=topic.id).first()
    if record is None:
        record = LearningProgress(user_id=current_user.id, topic_id=topic.id)
        db.session.add(record)
    record.completed = not record.completed
    db.session.commit()
    return jsonify(completed=record.completed)


def _ensure_career_path(title):
    if CareerPath.query.filter_by(title=title).first() is None:
        db.session.add(CareerPath(title=title, description=f"Skills for a {title} role.",
                                  required_skills=CAREER_SKILLS[title]))
