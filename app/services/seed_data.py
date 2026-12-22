from app.extensions import db
from app.models import CareerPath, Skill
from app.services.career_catalog import CAREER_DESCRIPTIONS, CAREER_SKILLS, SKILL_CATEGORIES


def seed_career_dataset():
    added = {"careers": 0, "skills": 0}

    for title, required_skills in CAREER_SKILLS.items():
        career = CareerPath.query.filter_by(title=title).first()
        if career is None:
            career = CareerPath(title=title)
            db.session.add(career)
            added["careers"] += 1
        career.description = CAREER_DESCRIPTIONS[title]
        career.required_skills = required_skills

        for name in required_skills:
            skill = Skill.query.filter_by(name=name).first()
            if skill is None:
                db.session.add(Skill(
                    name=name,
                    category=SKILL_CATEGORIES.get(name, "General"),
                ))
                added["skills"] += 1
            elif skill.category == "General":
                skill.category = SKILL_CATEGORIES.get(name, "General")

    db.session.commit()
    return added
