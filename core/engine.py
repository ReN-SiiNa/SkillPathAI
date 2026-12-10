"""Deterministic core: gap analysis, course path, readiness score.

Kept rule-based on purpose: the numbers a manager sees must be explainable and repeatable.
"""
import pandas as pd

from .taxonomy import LEVELS, SKILLS, name

IMPORTANCE_LABEL = {3: "Must-have", 2: "Important", 1: "Nice-to-have"}


def profile_levels(profile: list[dict]) -> dict[str, int]:
    return {s["id"]: int(s["level"]) for s in profile}


# ---------------------------------------------------------------- gap analysis
def gap_analysis(profile: dict[str, int], target: list[dict]) -> pd.DataFrame:
    rows = []
    for t in target:
        have, need = profile.get(t["id"], 0), int(t["level"])
        status = "Have" if have >= need else "Partial" if have > 0 else "Missing"
        rows.append({
            "skill_id": t["id"],
            "Skill": name(t["id"]),
            "Category": SKILLS[t["id"]]["category"],
            "Importance": IMPORTANCE_LABEL[t["importance"]],
            "importance": t["importance"],
            "You": LEVELS[have],
            "Needed": LEVELS[need],
            "have": have,
            "need": need,
            "Status": status,
            "priority": t["importance"] * max(0, need - have),
        })
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    order = {"Missing": 0, "Partial": 1, "Have": 2}
    return df.sort_values(["Status", "priority"], key=lambda c: c.map(order) if c.name == "Status" else -c).reset_index(drop=True)


# ---------------------------------------------------------------- readiness
def readiness(profile: dict[str, int], target: list[dict]) -> int:
    """Importance-weighted share of required proficiency already held, 0-100."""
    total = sum(t["importance"] for t in target)
    if not total:
        return 0
    got = sum(t["importance"] * min(profile.get(t["id"], 0), t["level"]) / t["level"] for t in target)
    return round(100 * got / total)


def readiness_breakdown(profile: dict[str, int], target: list[dict]) -> pd.DataFrame:
    total = sum(t["importance"] for t in target) or 1
    rows = []
    for t in target:
        share = t["importance"] / total * 100
        earned = share * min(profile.get(t["id"], 0), t["level"]) / t["level"]
        rows.append({"Skill": name(t["id"]), "Max points": round(share, 1), "Earned": round(earned, 1)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- learning path
def _ordered_gap_skills(gaps: pd.DataFrame) -> list[str]:
    """Gap skills by priority, but every skill after its prerequisites (that are also gaps)."""
    todo = gaps[gaps["Status"] != "Have"].sort_values("priority", ascending=False)["skill_id"].tolist()
    in_plan, ordered, visiting = set(todo), [], set()

    def visit(sid):
        if sid in ordered or sid in visiting:
            return
        visiting.add(sid)
        for p in SKILLS[sid]["prereqs"]:
            if p in in_plan:
                visit(p)
        visiting.discard(sid)
        ordered.append(sid)

    for sid in todo:
        visit(sid)
    return ordered


def build_path(profile: dict[str, int], target: list[dict], catalog: pd.DataFrame,
               weekly_hours: float, completed: set[str] | None = None) -> list[dict]:
    """Pick the smallest set of catalog courses that lifts each gap skill to the needed level,
    skip anything at or below the current level, order by prerequisites, then spread over weeks."""
    completed = completed or set()
    gaps = gap_analysis(profile, target)
    if gaps.empty:
        return []
    need = {t["id"]: t["level"] for t in target}
    gap_status = dict(zip(gaps["skill_id"], gaps["Status"]))
    steps = []
    for sid in _ordered_gap_skills(gaps):
        have = profile.get(sid, 0)
        for lvl in range(have + 1, need[sid] + 1):
            options = catalog[(catalog["skill_id"] == sid) & (catalog["level"] == lvl)].sort_values("hours")
            if options.empty:
                continue
            c = options.iloc[0]
            steps.append({
                "course_id": c["course_id"], "title": c["title"], "url": c["url"], "hours": float(c["hours"]),
                "skill_id": sid, "skill_name": name(sid), "level": lvl, "level_label": LEVELS[lvl],
                "from_level": lvl - 1, "from_label": LEVELS[lvl - 1], "gap_status": gap_status[sid],
            })
    # weeks: fill each week up to weekly_hours (a course never splits, a long course gets its own week)
    week, used = 1, 0.0
    for s in steps:
        if used and used + s["hours"] > weekly_hours:
            week, used = week + 1, 0.0
        s["week"], used = week, used + s["hours"]
        s["done"] = s["course_id"] in completed
    return steps


def apply_completions(profile: dict[str, int], steps: list[dict]) -> dict[str, int]:
    """Completed courses raise the skill to the course level."""
    updated = dict(profile)
    for s in steps:
        if s.get("done"):
            updated[s["skill_id"]] = max(updated.get(s["skill_id"], 0), s["level"])
    return updated
