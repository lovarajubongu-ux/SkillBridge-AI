from app.agents.career_advisor import SYSTEM_PROMPT as CAREER_PROMPT
from app.agents.coding_assistant import SYSTEM_PROMPT as CODING_PROMPT
from app.agents.interview_coach import SYSTEM_PROMPT as INTERVIEW_PROMPT
from app.agents.learning_roadmap import SYSTEM_PROMPT as ROADMAP_PROMPT
from app.agents.placement_preparation import SYSTEM_PROMPT as PLACEMENT_PROMPT
from app.agents.resume_analyzer import SYSTEM_PROMPT as RESUME_PROMPT
from app.agents.skill_gap_analyzer import SYSTEM_PROMPT as SKILLS_PROMPT
from app.agents.tutor import SYSTEM_PROMPT as TUTOR_PROMPT

AGENT_PROMPTS = {
    "tutor": TUTOR_PROMPT,
    "career": CAREER_PROMPT,
    "skills": SKILLS_PROMPT,
    "roadmap": ROADMAP_PROMPT,
    "interview": INTERVIEW_PROMPT,
    "resume": RESUME_PROMPT,
    "coding": CODING_PROMPT,
    "placement": PLACEMENT_PROMPT,
}
