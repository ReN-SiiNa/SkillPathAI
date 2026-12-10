"""Turn unstructured text (resume, job description) into skills on the shared taxonomy.

AI mode: the LLM reads the text and returns skills with levels and evidence.
Offline mode: alias matching plus simple level cues. Both outputs are validated against
the taxonomy, so nothing outside it can reach the gap engine.
"""
import re

from . import llm
from .taxonomy import IMPLIES, SKILLS, taxonomy_prompt_list

ADV_CUES = re.compile(r"advanced|expert|deep|architect|\bled\b|owned|\b([5-9]|1\d)\+?\s*(years|yrs)", re.I)
BEG_CUES = re.compile(r"curious|interested in|awareness|basic|familiar|coursework|course project|academic|beginner|exposure|learning|certification in progress|internship", re.I)
NICE_CUES = re.compile(r"nice to have|good to have|preferred|bonus|plus:", re.I)
MUST_CUES = re.compile(r"must have|required|requirements|responsibilit|you will|what you", re.I)


def _alias_regex(alias: str) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])", re.I)


_ALIAS_RX = {sid: [_alias_regex(a) for a in s["aliases"]] for sid, s in SKILLS.items()}


def _matches(text: str):
    """Yield (skill_id, match) for every alias hit."""
    for sid, rxs in _ALIAS_RX.items():
        for rx in rxs:
            for m in rx.finditer(text):
                yield sid, m


def _window(text: str, m: re.Match, size: int = 70) -> str:
    return text[max(0, m.start() - size): m.end() + size]


def _clause(text: str, m: re.Match) -> str:
    """The comma/semicolon-separated piece around a match, so 'advanced SQL, Git' only lifts SQL."""
    sent_start = max(text.rfind("\n", 0, m.start()), text.rfind(". ", 0, m.start())) + 1
    start = max([text.rfind(c, sent_start, m.start()) for c in ",;|("] + [sent_start - 1]) + 1
    ends = [i for i in (text.find(c, m.end()) for c in ",;|)\n") if i >= 0] + [len(text)]
    return text[start:min(ends)]


def _sentence(text: str, m: re.Match) -> str:
    start = max(text.rfind("\n", 0, m.start()), text.rfind(". ", 0, m.start())) + 1
    ends = [i for i in (text.find("\n", m.end()), text.find(". ", m.end())) if i >= 0]
    end = min(ends) if ends else len(text)
    return text[start:end].strip(" -•\t")[:160]


# ---------------------------------------------------------------- employee profile
GOAL_CUES = re.compile(r"\bgoal\b|aspir|wants? to|target role|promotion to|career objective", re.I)


def _profile_rules(text: str) -> list[dict]:
    found: dict[str, dict] = {}
    for sid, m in _matches(text):
        if GOAL_CUES.search(_sentence(text, m)):
            continue  # a stated goal is not a skill
        sent, clause = _sentence(text, m), _clause(text, m)
        # an action verb (led/owned/N years) lifts the whole sentence; adjectives only their own item
        adv = ADV_CUES.search(clause) or re.search(r"\bled\b|owned|\b([5-9]|1\d)\+?\s*(years|yrs)", sent, re.I)
        level = 3 if adv else 1 if (BEG_CUES.search(clause) or BEG_CUES.search(sent)) else 2
        cur = found.setdefault(sid, {"id": sid, "level": 0, "mentions": 0, "evidence": _sentence(text, m), "inferred": False})
        cur["mentions"] += 1
        if level > cur["level"]:
            cur["level"], cur["evidence"] = level, _sentence(text, m)
    for s in found.values():
        s.pop("mentions")
    return list(found.values())


def _add_inferred(skills: list[dict]) -> list[dict]:
    by_id = {s["id"]: s for s in skills}
    for s in list(skills):
        for target, cap in IMPLIES.get(s["id"], []):
            lvl = min(s["level"], cap)
            if target in SKILLS and lvl > by_id.get(target, {"level": 0})["level"]:
                if target in by_id:
                    continue  # stated skills win; we never lower or override them
                by_id[target] = {"id": target, "level": lvl, "inferred": True,
                                 "evidence": f"Inferred from {SKILLS[s['id']]['name']} experience"}
    return list(by_id.values())


def _clean(skills, keys=("id", "level")) -> list[dict]:
    out, seen = [], set()
    for s in skills or []:
        if not isinstance(s, dict) or s.get("id") not in SKILLS or s["id"] in seen:
            continue
        try:
            s["level"] = max(0, min(3, int(s.get("level", 2))))
        except (TypeError, ValueError):
            continue
        seen.add(s["id"])
        out.append(s)
    return out


def extract_profile(text: str) -> tuple[list[dict], str]:
    """Return (skills, source) where source is 'ai' or 'rules'."""
    data = llm.chat_json(
        "You are a skills analyst for a technology consulting firm. Map the employee's resume and "
        "project history to the skill taxonomy below. Use ONLY these ids.\n"
        "Levels: 1 beginner (coursework, exposure), 2 intermediate (used on real projects), "
        "3 advanced (led, architected, several years). Include skills that are clearly implied by "
        "the work even if not listed, and mark those inferred=true. Evidence = a short quote or "
        "paraphrase from the text.\nTaxonomy:\n" + taxonomy_prompt_list(),
        "Resume:\n" + text[:12000] + '\n\nReturn {"skills":[{"id":"","level":1,"evidence":"","inferred":false}]}',
    )
    if isinstance(data, dict) and _clean(data.get("skills")):
        skills = _clean(data["skills"])
        for s in skills:
            s["inferred"] = bool(s.get("inferred"))
            s["evidence"] = str(s.get("evidence", ""))[:200]
        return _add_inferred(skills), "ai"
    return _add_inferred(_profile_rules(text)), "rules"


# ---------------------------------------------------------------- target role / JD
def _target_rules(text: str) -> list[dict]:
    found: dict[str, dict] = {}
    importance = 3
    for line in text.splitlines():
        if NICE_CUES.search(line):
            importance = 1
        elif MUST_CUES.search(line):
            importance = 3
        for sid, rxs in _ALIAS_RX.items():
            if any(rx.search(line) for rx in rxs):
                level = 3 if re.search(r"expert|strong|advanced|deep|proven", line, re.I) else \
                    1 if re.search(r"familiar|basic|exposure|awareness|nice to have", line, re.I) else 2
                cur = found.get(sid)
                if not cur or importance > cur["importance"] or level > cur["level"]:
                    found[sid] = {"id": sid, "level": level if importance > 1 else min(level, 2),
                                  "importance": max(importance, cur["importance"] if cur else 0)}
    return list(found.values())


def extract_target(text: str) -> tuple[list[dict], str]:
    data = llm.chat_json(
        "You read job descriptions, role profiles and client tech stacks for a technology consulting "
        "firm. List the skills the role needs, mapped to the taxonomy below, using ONLY these ids. "
        "level = proficiency the role needs (1 beginner, 2 intermediate, 3 advanced). "
        "importance = 3 must-have, 2 important, 1 nice-to-have. At most 15 skills.\nTaxonomy:\n"
        + taxonomy_prompt_list(),
        "Role text:\n" + text[:8000] + '\n\nReturn {"title":"","skills":[{"id":"","level":2,"importance":3}]}',
    )
    if isinstance(data, dict) and _clean(data.get("skills")):
        skills = _clean(data["skills"])
        for s in skills:
            s["importance"] = max(1, min(3, int(s.get("importance", 2) or 2)))
            s["level"] = max(1, s["level"])
        return skills, "ai"
    return _target_rules(text), "rules"


# ---------------------------------------------------------------- plan explanations
def explain_plan(person: str, target_title: str, steps: list[dict]) -> tuple[dict, str]:
    """One short 'why this course' line per course id."""
    if not steps:
        return {}, "rules"
    brief = [{"course_id": s["course_id"], "title": s["title"], "skill": s["skill_name"],
              "from_level": s["from_level"], "to_level": s["level"], "status": s["gap_status"]} for s in steps]
    data = llm.chat_json(
        "You are a supportive learning coach at a consulting firm. For each course, write ONE sentence "
        "(max 22 words) telling the employee why it is in their plan, referring to the gap it closes "
        "and the target role. Do not invent courses.",
        f"Employee: {person}\nTarget: {target_title}\nCourses: {brief}\n"
        'Return {"reasons":{"<course_id>":"<sentence>"}, "coach_note":"<2 sentences of encouragement and focus>"}',
        temperature=0.4,
    )
    if isinstance(data, dict) and isinstance(data.get("reasons"), dict):
        ids = {s["course_id"] for s in steps}
        reasons = {k: str(v) for k, v in data["reasons"].items() if k in ids}
        reasons["_coach"] = str(data.get("coach_note", ""))
        return reasons, "ai"
    reasons = {}
    for s in steps:
        verb = "builds" if s["gap_status"] == "Missing" else "takes"
        reasons[s["course_id"]] = (
            f"{s['title']} {verb} your {s['skill_name']} from {s['from_label']} to {s['level_label']}, "
            f"which {target_title} needs."
        )
    return reasons, "rules"
