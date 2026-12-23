import json

from flask import Blueprint, current_app, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy.exc import SQLAlchemyError

from app.agents.coordinator import respond
from app.extensions import db, limiter
from app.models import (
    AIConversation, AIMessage, Assessment, AssessmentResult, CodingSubmission,
    InterviewAnswer, InterviewQuestion, InterviewSession, LearningProgress,
    LearningRoadmap, RoadmapTopic, StudentSkill,
)
from app.services.ai_service import ai_provider_status
from app.services.career_catalog import CAREER_SKILLS
from app.services.resume_service import analyze_resume_upload

ai_bp = Blueprint("ai", __name__, url_prefix="/api/ai")
agent_api_bp = Blueprint("agent_api", __name__, url_prefix="/api/agents")

AGENT_OPERATIONS = {
    "tutor": "chat",
    "career": "recommend",
    "skills": "analyze",
    "roadmap": "generate",
    "interview": "start",
    "coding": "assist",
    "placement": "generate",
}


@ai_bp.post("/<agent_type>")
@login_required
@limiter.limit("20 per minute")
def chat(agent_type):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        payload = {}
    try:
        message = _validated_message(payload)
        result = _respond_and_save(agent_type, message, payload.get("conversation_id"))
    except InvalidRequest as error:
        return jsonify(error="invalid_message", message=str(error)), 400
    except ConversationNotFound:
        return jsonify(error="conversation_not_found"), 404
    except DatabaseWriteError as error:
        return jsonify(error="database_unavailable", message=str(error)), 503
    except ValueError:
        return jsonify(error="unsupported_agent"), 404
    except RuntimeError as error:
        return jsonify(error="ai_unavailable", message=str(error)), 503
    return jsonify(result)


@ai_bp.get("/<agent_type>/conversations")
@login_required
def list_conversations(agent_type):
    if agent_type not in AGENT_OPERATIONS and agent_type != "resume":
        return jsonify(error="unsupported_agent"), 404
    conversations = AIConversation.query.filter_by(
        user_id=current_user.id,
        agent_type=agent_type,
    ).order_by(AIConversation.created_at.desc()).limit(20).all()
    items = []
    for conversation in conversations:
        first_message = AIMessage.query.filter_by(
            conversation_id=conversation.id,
            role="user",
        ).order_by(AIMessage.id.asc()).first()
        items.append({
            "id": conversation.id,
            "title": (first_message.content[:80] if first_message else "Conversation"),
            "created_at": conversation.created_at.isoformat(),
        })
    return jsonify(conversations=items)


@ai_bp.get("/<agent_type>/conversations/<int:conversation_id>")
@login_required
def get_conversation(agent_type, conversation_id):
    conversation = AIConversation.query.filter_by(
        id=conversation_id,
        user_id=current_user.id,
        agent_type=agent_type,
    ).first()
    if conversation is None:
        return jsonify(error="conversation_not_found"), 404
    messages = AIMessage.query.filter_by(
        conversation_id=conversation.id
    ).order_by(AIMessage.id.asc()).all()
    return jsonify(
        conversation_id=conversation.id,
        messages=[{"role": message.role, "content": message.content} for message in messages],
    )


@agent_api_bp.post("/<agent_type>/<operation>")
@login_required
@limiter.limit("20 per minute")
def operate(agent_type, operation):
    if agent_type == "resume" and operation == "analyze":
        return _analyze_resume_api()
    if agent_type == "interview" and operation == "evaluate":
        return _evaluate_interview_api()
    if agent_type not in AGENT_OPERATIONS or operation != AGENT_OPERATIONS[agent_type]:
        return jsonify(error="unsupported_agent_operation"), 404

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="invalid_request", message="Send a JSON object."), 400

    try:
        if agent_type == "skills":
            career = payload.get("career")
            if not isinstance(career, str) or career not in CAREER_SKILLS:
                raise InvalidRequest("Choose a supported career path.")
            readiness = _skill_readiness(career)
            extra_context = (
                f"Selected career: {career}\n"
                f"Readiness: {readiness['score']}% using {readiness['formula']}\n"
                f"Skill breakdown: {json.dumps(readiness['skills'])}"
            )
            message = _validated_message(
                payload,
                default=f"Analyze my skill gaps for the {career} career path.",
            )
            result = _respond_and_save(
                agent_type, message, payload.get("conversation_id"), extra_context
            )
            result["readiness"] = readiness
        elif agent_type == "coding":
            language = payload.get("language")
            code = payload.get("code", "")
            task = payload.get("task", "explain")
            if not isinstance(language, str) or language not in {"C", "Python", "Java"}:
                raise InvalidRequest("Choose C, Python, or Java.")
            if not isinstance(code, str) or len(code) > 20000:
                raise InvalidRequest("Code must be text no longer than 20,000 characters.")
            if not isinstance(task, str) or task not in {
                "explain", "debug", "improve", "algorithm", "practice"
            }:
                raise InvalidRequest("Choose a supported coding-assistance task.")
            message = _validated_message(
                payload,
                default=f"Task: {task}\nLanguage: {language}\nCode or details:\n{code}",
            )
            if code and code not in message:
                message = f"Task: {task}\nLanguage: {language}\nCode:\n{code}\n\nRequest: {message}"
            result = _respond_and_save(
                agent_type, message, payload.get("conversation_id")
            )
        elif agent_type == "interview":
            interview_type = payload.get("interview_type", "technical")
            if not isinstance(interview_type, str) or interview_type not in {
                "technical", "hr", "programming", "project"
            }:
                raise InvalidRequest("Choose a supported interview type.")
            subject = payload.get("subject", "Python, Java, C, DBMS, DSA, or OOP")
            if not isinstance(subject, str) or len(subject) > 120:
                raise InvalidRequest("Interview subject must be text no longer than 120 characters.")
            message = (
                f"Generate one {interview_type} mock interview question about "
                f"{subject.strip() or 'general placement preparation'}. Return only the question."
            )
            result = _respond_and_save(
                agent_type, message, payload.get("conversation_id")
            )
            session = InterviewSession(
                user_id=current_user.id,
                interview_type=interview_type,
            )
            db.session.add(session)
            try:
                _flush_ai_data()
                question = InterviewQuestion(
                    session_id=session.id,
                    prompt=result["answer"],
                )
                db.session.add(question)
                _commit_ai_data()
            except DatabaseWriteError:
                raise
            except SQLAlchemyError as error:
                db.session.rollback()
                current_app.logger.exception("Interview question could not be saved")
                raise DatabaseWriteError(
                    "The interview question could not be saved. Please try again."
                ) from error
            result["interview"] = {
                "session_id": session.id,
                "question_id": question.id,
                "question": question.prompt,
            }
        elif agent_type == "roadmap":
            title = payload.get("title")
            if title is not None and (
                not isinstance(title, str) or not title.strip() or len(title.strip()) > 160
            ):
                raise InvalidRequest("Roadmap title must be text up to 160 characters.")
            goal = title.strip() if isinstance(title, str) else (
                current_user.profile.career_interest if current_user.profile else ""
            )
            message = _validated_message(
                payload,
                default=f"Create a learning roadmap for {goal or 'my technical career goal'}.",
            )
            message += (
                "\n\nReturn only valid JSON with this shape: "
                '{"title":"...","topics":[{"title":"...","description":"..."}]}. '
                "Include 5 to 10 topics ordered from foundational to advanced."
            )
            result = _respond_and_save(
                agent_type, message, payload.get("conversation_id")
            )
        else:
            message = _validated_message(payload)
            result = _respond_and_save(
                agent_type, message, payload.get("conversation_id")
            )
    except InvalidRequest as error:
        return jsonify(error="invalid_request", message=str(error)), 400
    except ConversationNotFound:
        return jsonify(error="conversation_not_found"), 404
    except DatabaseWriteError as error:
        return jsonify(error="database_unavailable", message=str(error)), 503
    except RuntimeError as error:
        return jsonify(error="ai_unavailable", message=str(error)), 503

    if agent_type == "roadmap":
        try:
            roadmap_data = _parse_roadmap(result["answer"])
        except ValueError as error:
            return jsonify(error="invalid_ai_response", message=str(error)), 502
        roadmap = LearningRoadmap(user_id=current_user.id, title=roadmap_data["title"])
        roadmap.topics = [
            RoadmapTopic(title=item["title"], description=item["description"], position=index)
            for index, item in enumerate(roadmap_data["topics"], 1)
        ]
        db.session.add(roadmap)
        try:
            _flush_ai_data()
            _commit_ai_data()
        except DatabaseWriteError as error:
            return jsonify(error="database_unavailable", message=str(error)), 503
        result["roadmap"] = {
            "id": roadmap.id,
            "title": roadmap.title,
            "topics": [
                {"title": topic.title, "description": topic.description}
                for topic in roadmap.topics
            ],
        }
    return jsonify(result)


class InvalidRequest(ValueError):
    pass


class ConversationNotFound(ValueError):
    pass


class DatabaseWriteError(RuntimeError):
    pass


def _validated_message(payload, default=None):
    message = payload.get("message", default)
    if not isinstance(message, str):
        raise InvalidRequest("Enter a text message.")
    message = message.strip()
    if not message or len(message) > 4000:
        raise InvalidRequest("Enter a message of up to 4,000 characters.")
    return message


def _respond_and_save(agent_type, message, conversation_id=None, extra_context=""):
    conversation = None
    if conversation_id is not None:
        try:
            numeric_id = int(conversation_id)
        except (ValueError, TypeError):
            raise ConversationNotFound()
        conversation = AIConversation.query.filter_by(
            id=numeric_id, user_id=current_user.id, agent_type=agent_type
        ).first()
        if conversation is None:
            raise ConversationNotFound()

    context_lines = []
    profile = current_user.profile
    context_lines.append(
        f"Student career interest: {profile.career_interest or 'not set'}"
        if profile else "Student profile not set."
    )
    skills = StudentSkill.query.filter_by(user_id=current_user.id).all()
    context_lines.extend(
        f"Self-reported skill: {item.skill.name} at {item.current_level}%"
        for item in skills if item.skill
    )
    if agent_type == "roadmap":
        roadmap = LearningRoadmap.query.filter_by(
            user_id=current_user.id
        ).order_by(LearningRoadmap.created_at.desc()).first()
        if roadmap:
            topic_ids = [topic.id for topic in roadmap.topics]
            completed_ids = {
                progress.topic_id
                for progress in LearningProgress.query.filter_by(
                    user_id=current_user.id,
                    completed=True,
                ).filter(LearningProgress.topic_id.in_(topic_ids)).all()
            } if topic_ids else set()
            completed_topics = [
                topic.title for topic in roadmap.topics if topic.id in completed_ids
            ]
            pending_topics = [
                topic.title for topic in roadmap.topics if topic.id not in completed_ids
            ]
            context_lines.append(
                f"Current roadmap: {roadmap.title}. Completed topics: "
                f"{completed_topics or 'none'}. Pending topics: {pending_topics or 'none'}."
            )
    elif agent_type == "placement":
        context_lines.extend([
            "Saved coding submissions: "
            f"{CodingSubmission.query.filter_by(user_id=current_user.id).count()}",
            "Interview sessions completed or started: "
            f"{InterviewSession.query.filter_by(user_id=current_user.id).count()}",
        ])
    if agent_type in {"skills", "placement"}:
        results = db.session.query(
            Assessment.title, AssessmentResult.score
        ).join(
            Assessment, Assessment.id == AssessmentResult.assessment_id
        ).filter(
            AssessmentResult.user_id == current_user.id
        ).order_by(
            AssessmentResult.created_at.desc()
        ).limit(10).all()
        context_lines.extend(
            f"Recorded assessment result: {title} scored {score}%"
            for title, score in results
        )
    if extra_context:
        context_lines.append(extra_context)
    if conversation:
        recent_messages = AIMessage.query.filter_by(
            conversation_id=conversation.id
        ).order_by(AIMessage.created_at.desc()).limit(8).all()
        context_lines.extend(
            f"Previous {item.role}: {item.content}"
            for item in reversed(recent_messages)
        )

    answer, mode = respond(agent_type, message, "\n".join(context_lines))
    try:
        if conversation is None:
            conversation = AIConversation(user_id=current_user.id, agent_type=agent_type)
            db.session.add(conversation)
            db.session.flush()
        db.session.add_all([
            AIMessage(conversation_id=conversation.id, role="user", content=message),
            AIMessage(conversation_id=conversation.id, role="assistant", content=answer),
        ])
        _commit_ai_data()
    except SQLAlchemyError as error:
        db.session.rollback()
        current_app.logger.exception("AI conversation could not be saved")
        raise DatabaseWriteError(
            "The AI response could not be saved. Check the database connection and try again."
        ) from error
    return {
        "answer": answer,
        "mode": mode,
        "conversation_id": conversation.id,
    }


def _skill_readiness(career):
    required = CAREER_SKILLS[career]
    skill_rows = {
        item.skill.name.casefold(): item.current_level
        for item in StudentSkill.query.filter_by(user_id=current_user.id).all()
        if item.skill
    }
    target = 70
    skills = [
        {
            "name": name,
            "current": skill_rows.get(name.casefold(), 0),
            "target": target,
        }
        for name in required
    ]
    score = round(
        sum(min(item["current"], target) for item in skills) /
        (len(skills) * target) * 100
    ) if skills else 0
    return {
        "score": score,
        "formula": "mean(min(self-reported level, 70) / 70) × 100 across required career skills",
        "skills": skills,
    }


def _parse_roadmap(answer):
    candidate = answer.strip()
    if candidate.startswith("```"):
        candidate = candidate.strip("`")
        if candidate.startswith("json"):
            candidate = candidate[4:].strip()
    if not candidate.startswith("{"):
        start, end = candidate.find("{"), candidate.rfind("}")
        candidate = candidate[start:end + 1] if start >= 0 and end > start else ""
    try:
        result = json.loads(candidate)
    except (TypeError, json.JSONDecodeError) as error:
        raise ValueError("The AI did not return valid roadmap JSON. Please retry.") from error
    if not isinstance(result, dict):
        raise ValueError("The AI roadmap response did not match the required format.")
    title = result.get("title")
    topics = result.get("topics")
    if (
        not isinstance(title, str) or not title.strip() or len(title.strip()) > 160
        or not isinstance(topics, list) or not 2 <= len(topics) <= 30
    ):
        raise ValueError("The AI roadmap response did not match the required format.")
    validated_topics = []
    for topic in topics:
        if not isinstance(topic, dict):
            raise ValueError("The AI roadmap response did not match the required format.")
        name, description = topic.get("title"), topic.get("description", "")
        if (
            not isinstance(name, str) or not name.strip() or len(name.strip()) > 180
            or not isinstance(description, str) or len(description) > 2000
        ):
            raise ValueError("The AI roadmap response did not match the required format.")
        validated_topics.append({"title": name.strip(), "description": description.strip()})
    return {"title": title.strip(), "topics": validated_topics}


def _evaluate_interview_api():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="invalid_request", message="Send a JSON object."), 400
    answer = payload.get("answer")
    question_id = payload.get("question_id")
    if not isinstance(answer, str) or not answer.strip() or len(answer) > 5000:
        return jsonify(error="invalid_request", message="Enter an answer of up to 5,000 characters."), 400
    try:
        question_id = int(question_id)
    except (ValueError, TypeError):
        return jsonify(error="invalid_request", message="A valid question_id is required."), 400
    question = InterviewQuestion.query.join(InterviewSession).filter(
        InterviewQuestion.id == question_id,
        InterviewSession.user_id == current_user.id,
    ).first()
    if question is None:
        return jsonify(error="not_found"), 404
    try:
        feedback = _respond_and_save(
            "interview",
            f"Interview question: {question.prompt}\nStudent answer: {answer.strip()}",
        )
    except DatabaseWriteError as error:
        return jsonify(error="database_unavailable", message=str(error)), 503
    except RuntimeError as error:
        return jsonify(error="ai_unavailable", message=str(error)), 503
    db.session.add(InterviewAnswer(
        question_id=question.id,
        user_id=current_user.id,
        answer=answer.strip(),
        feedback=feedback["answer"],
    ))
    try:
        _commit_ai_data()
    except DatabaseWriteError as error:
        return jsonify(error="database_unavailable", message=str(error)), 503
    feedback["feedback"] = feedback["answer"]
    return jsonify(feedback)


def _analyze_resume_api():
    upload = request.files.get("resume")
    if not upload or not upload.filename:
        return jsonify(error="invalid_request", message="Choose a PDF resume to upload."), 400
    provider_status = ai_provider_status()
    if provider_status not in {"local", "configured"}:
        return jsonify(
            error="ai_unavailable",
            message="Configure a live AI provider before analyzing a resume.",
        ), 503
    if request.form.get("ai_consent") != "yes":
        return jsonify(
            error="consent_required",
            message="Confirm that you agree to send the extracted resume text to the configured AI provider.",
        ), 400
    try:
        analysis = analyze_resume_upload(
            upload, request.form.get("job_description", "")
        )
    except ValueError as error:
        return jsonify(error="invalid_resume", message=str(error)), 400
    except RuntimeError as error:
        return jsonify(error="ai_unavailable", message=str(error)), 503
    except SQLAlchemyError:
        current_app.logger.exception("Resume analysis could not be saved")
        return jsonify(
            error="database_unavailable",
            message="Resume analysis could not be saved. Please try again.",
        ), 503
    return jsonify(analysis=analysis)


def _commit_ai_data():
    try:
        db.session.commit()
    except SQLAlchemyError as error:
        db.session.rollback()
        current_app.logger.exception("AI-generated data could not be saved")
        raise DatabaseWriteError(
            "AI-generated data could not be saved. Check the database connection and try again."
        ) from error


def _flush_ai_data():
    try:
        db.session.flush()
    except SQLAlchemyError as error:
        db.session.rollback()
        current_app.logger.exception("AI-generated data could not be prepared for saving")
        raise DatabaseWriteError(
            "AI-generated data could not be saved. Check the database connection and try again."
        ) from error
