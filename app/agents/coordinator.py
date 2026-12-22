from app.agents.knowledge_base import retrieve_knowledge
from app.agents.prompts import AGENT_PROMPTS
from app.services.ai_service import generate_response


def respond(agent_type, message, context=""):
    if agent_type not in AGENT_PROMPTS:
        raise ValueError("Unsupported AI agent.")
    references = retrieve_knowledge(agent_type, message)
    system_prompt = AGENT_PROMPTS[agent_type]
    fallback_answer = None
    if references:
        reference_notes = "\n".join(
            f"- {item['title']}: {item['content']}" for item in references
        )
        system_prompt = (
            f"{system_prompt}\n\n"
            "Use these curated SkillBridge reference notes when relevant. They are "
            "foundational guidance, not live job-market data. Do not invent "
            "credentials, statistics, or facts beyond the notes.\n"
            f"{reference_notes}"
        )
        fallback_answer = "\n\n".join(
            f"{item['title']}\n{item['content']}" for item in references
        )
    return generate_response(
        system_prompt,
        message,
        context,
        fallback_answer=fallback_answer,
    )
