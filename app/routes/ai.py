from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from app.agents.coordinator import respond
from app.extensions import db, limiter
from app.models import AIConversation, AIMessage, StudentSkill

ai_bp = Blueprint("ai", __name__, url_prefix="/api/ai")


@ai_bp.post("/<agent_type>")
@login_required
@limiter.limit("20 per minute")
def chat(agent_type):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        payload = {}
    message = payload.get("message")
    if not isinstance(message, str):
        message = ""
    else:
        message = message.strip()
    if not message or len(message) > 4000:
        return jsonify(error="invalid_message", message="Enter a message of up to 4,000 characters."), 400
    conversation_id = payload.get("conversation_id")
    conversation = None
    if conversation_id is not None:
        try:
            conversation = AIConversation.query.filter_by(id=int(conversation_id), user_id=current_user.id).first()
        except (ValueError, TypeError):
            conversation = None
        if conversation is None:
            return jsonify(error="conversation_not_found"), 404
    skills = StudentSkill.query.filter_by(user_id=current_user.id).all()
    profile = current_user.profile
    context_lines = [
        f"Student career interest: {profile.career_interest or 'not set'}" if profile else "Student profile not set."
    ]
    context_lines.extend(f"Self-reported skill: {item.skill.name} at {item.current_level}%" for item in skills if item.skill)
    if conversation:
        recent_messages = AIMessage.query.filter_by(conversation_id=conversation.id).order_by(
            AIMessage.created_at.desc()
        ).limit(8).all()
        context_lines.extend(
            f"Previous {item.role}: {item.content}" for item in reversed(recent_messages)
        )
    try:
        answer, mode = respond(agent_type, message, "\n".join(context_lines))
    except ValueError:
        return jsonify(error="unsupported_agent"), 404
    except RuntimeError as error:
        return jsonify(error="ai_unavailable", message=str(error)), 503
    if conversation is None:
        conversation = AIConversation(user_id=current_user.id, agent_type=agent_type)
        db.session.add(conversation)
        db.session.flush()
    db.session.add_all([
        AIMessage(conversation_id=conversation.id, role="user", content=message),
        AIMessage(conversation_id=conversation.id, role="assistant", content=answer),
    ])
    db.session.commit()
    return jsonify(answer=answer, mode=mode, conversation_id=conversation.id)
