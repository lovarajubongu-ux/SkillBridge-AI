from flask import Blueprint, render_template
from flask_login import current_user, login_required
from sqlalchemy import func

from app.extensions import db
from app.models import Assessment, AssessmentResult, LearningProgress, LearningRoadmap, StudentSkill
from app.services.career_catalog import CAREER_DESCRIPTIONS, CAREER_SKILLS

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.get("/")
def home():
    if current_user.is_authenticated:
        return _render_dashboard(current_user.id)
    return render_template("landing.html")


@dashboard_bp.get("/dashboard")
@login_required
def index():
    return _render_dashboard(current_user.id)


def _render_dashboard(user_id):
    stats = _dashboard_stats(user_id)
    chart_data = {
        "skills": stats["skills"][:5],
        "assessment_labels": stats["assessment_labels"],
        "assessment_values": stats["assessment_values"],
    }
    return render_template("dashboard.html", stats=stats, chart_data=chart_data)


def _dashboard_stats(user_id):
    skill_rows = StudentSkill.query.filter_by(user_id=user_id).all()
    skills = [{"name": row.skill.name, "level": row.current_level} for row in skill_rows if row.skill]
    roadmaps = LearningRoadmap.query.filter_by(user_id=user_id).order_by(
        LearningRoadmap.created_at.desc()
    ).limit(1).all()
    topics = roadmaps[0].topics if roadmaps else []
    topic_ids = [topic.id for topic in topics]
    progress_rows = LearningProgress.query.filter(
        LearningProgress.user_id == user_id,
        LearningProgress.topic_id.in_(topic_ids) if topic_ids else False,
    ).all() if topic_ids else []
    progress = {row.topic_id: row.completed for row in progress_rows}
    completed = sum(1 for topic in topics if progress.get(topic.id, False))
    assessment_score = db.session.query(func.avg(AssessmentResult.score)).filter_by(user_id=user_id).scalar()
    assessments = db.session.query(AssessmentResult, Assessment.title).join(
        Assessment, Assessment.id == AssessmentResult.assessment_id
    ).filter(AssessmentResult.user_id == user_id).order_by(
        AssessmentResult.created_at.desc()
    ).limit(6).all()
    skill_levels = {item["name"].casefold(): item["level"] for item in skills}
    career_recommendations = []
    for title, required_skills in CAREER_SKILLS.items():
        known = [skill_levels[name.casefold()] for name in required_skills if name.casefold() in skill_levels]
        match = round(sum(known) / len(required_skills)) if known else 0
        career_recommendations.append({
            "title": title,
            "description": CAREER_DESCRIPTIONS[title],
            "match": match,
            "tracked": len(known),
            "total": len(required_skills),
        })
    career_recommendations.sort(key=lambda item: (item["title"] != (
        current_user.profile.career_interest if current_user.profile else ""
    ), -item["match"], item["title"]))
    return {
        "skills": skills,
        "skill_readiness": round(sum(item["level"] for item in skills) / len(skills)) if skills else 0,
        "roadmaps": roadmaps,
        "topics": topics,
        "progress": progress,
        "completed_topics": completed,
        "topic_count": len(topic_ids),
        "assessment_score": round(assessment_score) if assessment_score is not None else None,
        "assessment_count": len(assessments),
        "assessment_labels": [title for _, title in reversed(assessments)],
        "assessment_values": [result.score for result, _ in reversed(assessments)],
        "career_recommendations": career_recommendations[:4],
        "career_interest": current_user.profile.career_interest if current_user.profile else "",
    }
