import re

from app.services.career_catalog import CAREER_DESCRIPTIONS, CAREER_SKILLS


_STOP_WORDS = {
    "a", "an", "and", "are", "for", "from", "how", "i", "in", "is", "it",
    "me", "of", "on", "or", "should", "the", "to", "what", "with", "you",
}

_KNOWLEDGE = (
    {
        "title": "Loops and iteration",
        "agents": ("tutor", "coding", "interview"),
        "keywords": ("loop", "loops", "iteration", "iterate", "for", "while"),
        "content": (
            "A loop repeats a block of instructions. Use a for-loop when processing "
            "items in a collection, and a while-loop when repetition depends on a "
            "condition. Check that the loop makes progress and test empty and "
            "single-item inputs to catch off-by-one errors."
        ),
    },
    {
        "title": "Python lists",
        "agents": ("tutor", "coding", "skills"),
        "keywords": ("python", "list", "lists", "append", "index", "sequence"),
        "content": (
            "A Python list is an ordered, mutable collection. Read an item by its "
            "zero-based index, add an item with append(), and loop over the list "
            "directly when you need each value. Check for an empty list before "
            "accessing an index."
        ),
    },
    {
        "title": "SQL query basics",
        "agents": ("tutor", "coding", "skills", "career"),
        "keywords": ("sql", "query", "select", "where", "join", "database"),
        "content": (
            "A basic SQL query selects named columns from a table, then uses WHERE "
            "to filter rows. JOIN combines related tables through a shared key. "
            "Start with a small SELECT, verify row counts after each join, and use "
            "GROUP BY only when aggregating."
        ),
    },
    {
        "title": "A practical Git workflow",
        "agents": ("tutor", "coding", "placement", "career"),
        "keywords": ("git", "github", "commit", "branch", "version", "control"),
        "content": (
            "A simple Git workflow is: inspect changes, make one focused change, "
            "review the diff, commit with a clear message, and push the branch. "
            "Keep secrets and local environment files out of commits."
        ),
    },
    {
        "title": "Debugging checklist",
        "agents": ("tutor", "coding", "skills"),
        "keywords": ("debug", "debugging", "bug", "error", "fix", "traceback"),
        "content": (
            "Reproduce the problem with the smallest input, read the first relevant "
            "error message, and identify the failing assumption. Change one thing "
            "at a time, add a focused test for the failure, then rerun the nearby "
            "tests."
        ),
    },
    {
        "title": "Coding problem approach",
        "agents": ("coding", "interview", "tutor"),
        "keywords": ("coding", "algorithm", "problem", "complexity", "edge", "case"),
        "content": (
            "Clarify the input and expected output, work through a small example, "
            "and describe a straightforward solution before optimizing. State time "
            "and space complexity, then test empty input, duplicates, boundaries, "
            "and the normal case."
        ),
    },
    {
        "title": "STAR interview structure",
        "agents": ("interview", "placement", "career"),
        "keywords": ("interview", "behavioral", "star", "challenge", "situation", "answer"),
        "content": (
            "For a behavioral interview answer, use STAR: describe the Situation, "
            "your Task, the Actions you personally took, and the Result. Keep the "
            "context brief, be specific about your contribution, and do not invent "
            "results or metrics."
        ),
    },
    {
        "title": "Evidence-based resume bullets",
        "agents": ("resume", "career", "placement"),
        "keywords": ("resume", "bullet", "experience", "achievement", "impact", "cv"),
        "content": (
            "A useful resume bullet starts with an action, explains the work and "
            "tools used, and ends with a result when one can be verified. Use "
            "specific outcomes you can explain in an interview; never add made-up "
            "metrics or experience."
        ),
    },
    {
        "title": "Portfolio project planning",
        "agents": ("career", "placement", "roadmap"),
        "keywords": ("portfolio", "project", "projects", "github", "showcase"),
        "content": (
            "A portfolio project is strongest when it solves a clearly stated "
            "problem, has a working core flow, includes a readable README and "
            "tests, and explains design trade-offs. A small finished project is "
            "more useful than several unfinished copies of tutorials."
        ),
    },
    {
        "title": "Data analysis workflow",
        "agents": ("tutor", "career", "roadmap", "skills"),
        "keywords": ("data", "analyst", "analysis", "cleaning", "visualization", "statistics"),
        "content": (
            "A basic analysis workflow is to define the question, inspect and clean "
            "the data, summarize it with appropriate statistics, visualize the "
            "important patterns, and explain limitations before recommending an "
            "action."
        ),
    },
    {
        "title": "Machine learning project workflow",
        "agents": ("tutor", "career", "roadmap", "skills"),
        "keywords": ("machine", "learning", "model", "training", "evaluation", "dataset"),
        "content": (
            "Start an ML project by defining the target and a simple baseline. "
            "Separate training and evaluation data before tuning, choose metrics "
            "that fit the task, check for leakage and bias, and document where the "
            "model is unreliable."
        ),
    },
    {
        "title": "REST API fundamentals",
        "agents": ("tutor", "coding", "career", "skills"),
        "keywords": ("rest", "api", "http", "endpoint", "request", "response"),
        "content": (
            "A REST-style API exposes resources through endpoints and uses HTTP "
            "methods such as GET to read and POST to create or submit data. Return "
            "clear status codes, validate inputs on the server, and avoid putting "
            "credentials in URLs or browser code."
        ),
    },
    {
        "title": "A measurable learning plan",
        "agents": ("roadmap", "skills", "placement", "career"),
        "keywords": ("learn", "learning", "roadmap", "plan", "practice", "skill", "goal"),
        "content": (
            "Choose one target role, identify a small set of foundational skills, "
            "and turn each skill into a practice task with a visible outcome. "
            "Review progress weekly and adjust the next task based on what you "
            "could demonstrate, not only time spent."
        ),
    },
)


def retrieve_knowledge(agent_type, query, limit=3):
    query_text = query.casefold()
    query_terms = _terms(query_text) - _STOP_WORDS
    candidates = list(_KNOWLEDGE)

    for title, skills in CAREER_SKILLS.items():
        title_terms = _terms(title)
        if title_terms and title_terms.issubset(query_terms):
            candidates.append({
                "title": f"{title} career profile",
                "agents": tuple(AGENT_TYPES),
                "keywords": tuple(title_terms),
                "content": (
                    f"{CAREER_DESCRIPTIONS[title]} Foundational skills include: "
                    f"{', '.join(skills)}."
                ),
            })

    matches = []
    for position, item in enumerate(candidates):
        if agent_type not in item["agents"]:
            continue
        score = len(query_terms.intersection(item["keywords"]))
        if score:
            if item["title"].casefold() in query_text:
                score += 3
            matches.append((score, position, item))

    matches.sort(key=lambda result: (-result[0], result[1]))
    return [item for _, _, item in matches[:limit]]


def _terms(value):
    return set(re.findall(r"[a-z0-9]+", value.casefold()))


AGENT_TYPES = (
    "tutor", "career", "skills", "roadmap", "interview", "resume",
    "coding", "placement",
)
