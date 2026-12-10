"""SkillPath AI — personalized, role-targeted learning paths on LinkedIn Learning.

Run:  streamlit run app.py
"""
import io
import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from core import linkedin, llm
from core.catalog import catalog_source, load_catalog, refresh_from_linkedin
from core.engine import (apply_completions, build_path, gap_analysis, profile_levels, readiness,
                         readiness_breakdown)
from core.extract import explain_plan, extract_profile, extract_target
from core.taxonomy import LEVELS, SKILLS, name
from ui import roadmap

DATA = Path(__file__).resolve().parent / "data"
BAR = "#2E6BE6"  # single series colour
NAME_TO_ID = {s["name"]: sid for sid, s in SKILLS.items()}
LABEL_TO_LEVEL = {v: k for k, v in LEVELS.items() if k > 0}

st.set_page_config(page_title="SkillPath AI", page_icon="🧭", layout="wide")


# ---------------------------------------------------------------- cached data + AI calls
@st.cache_data
def catalog():
    return load_catalog()


@st.cache_data
def targets():
    return json.loads((DATA / "targets.json").read_text(encoding="utf-8"))


@st.cache_data
def personas():
    return {
        "Priya Nair — fresher, awaiting first client": "fresher_priya.txt",
        "Rahul Mehta — data engineer, 3 weeks on bench": "bench_rahul.txt",
        "Ananya Rao — tech lead, aiming for promotion": "senior_ananya.txt",
    }


@st.cache_data(show_spinner=False)
def cached_profile(text: str, ai_on: bool):
    return extract_profile(text)


@st.cache_data(show_spinner=False)
def cached_target(text: str, ai_on: bool):
    return extract_target(text)


@st.cache_data(show_spinner=False)
def cached_reasons(person: str, title: str, steps_json: str, ai_on: bool):
    return explain_plan(person, title, json.loads(steps_json))


def read_upload(f) -> str:
    data = f.read()
    if f.name.lower().endswith(".pdf"):
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)
    if f.name.lower().endswith(".docx"):
        from docx import Document
        return "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)
    return data.decode("utf-8", errors="ignore")


PROFILE_COLS = ["Include", "Skill", "Level", "Inferred", "Evidence"]


def profile_to_df(profile: list[dict]) -> pd.DataFrame:
    rows = [{"Include": True, "Skill": name(s["id"]), "Level": LEVELS[max(1, s["level"])],
             "Inferred": bool(s.get("inferred")), "Evidence": s.get("evidence", "")}
            for s in profile if s["level"] > 0]
    df = pd.DataFrame(rows, columns=PROFILE_COLS)
    return df.sort_values(["Inferred", "Skill"]).reset_index(drop=True)


def df_to_levels(df: pd.DataFrame) -> dict[str, int]:
    """Skills the plan is built from: ticked rows only, so unticking removes a skill."""
    out = {}
    for _, r in df.iterrows():
        if not r.get("Include", True):
            continue
        sid, lvl = NAME_TO_ID.get(r["Skill"]), LABEL_TO_LEVEL.get(r["Level"])
        if sid and lvl:
            out[sid] = max(out.get(sid, 0), lvl)
    return out


ss = st.session_state


def reset_completions():
    """Clear ticked courses AND their checkbox widget state (stale widgets would re-tick)."""
    ss.completed = set()
    for k in [k for k in ss if isinstance(k, str) and k.startswith("done_")]:
        del ss[k]


def set_target(t: dict):
    """Switching to a different target starts its plan from scratch."""
    if not ss.target or ss.target.get("title") != t.get("title"):
        reset_completions()
    ss.target = t


ss.setdefault("profile_df", None)
ss.setdefault("editor_v", 0)
ss.setdefault("person", "")
ss.setdefault("target", None)
ss.setdefault("completed", set())
ss.setdefault("custom_targets", [])

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("## 🧭 SkillPath AI")
    st.caption("Your experience → your target role → only the courses you need.")
    page = st.radio("View", ["Employee: my learning path", "Manager: bench readiness", "How it works"],
                    label_visibility="collapsed")
    st.divider()
    ai_on = llm.is_enabled()
    if ai_on:
        st.success("AI mode: company Portkey gateway", icon="✅")
    else:
        st.info("Offline demo mode: rule-based extraction. Add PORTKEY_API_KEY to switch on AI.", icon="ℹ️")
    if llm.last_error():
        st.warning(f"Last AI call failed, used offline fallback.\n\n{llm.last_error()}")

    st.divider()
    if catalog_source() == "LinkedIn Learning API":
        st.success(f"Courses: live LinkedIn Learning catalog ({len(catalog())} courses)", icon="✅")
    elif linkedin.is_enabled():
        st.info("LinkedIn Learning key found. Pull the catalog to replace the sample courses.", icon="ℹ️")
    else:
        st.info("Courses: sample catalog with illustrative titles. Add LIL_CLIENT_ID / "
                "LIL_CLIENT_SECRET to pull the real LinkedIn Learning catalog.", icon="ℹ️")
    if linkedin.is_enabled() and st.button("Refresh courses from LinkedIn Learning", width="stretch"):
        with st.spinner("Pulling the LinkedIn Learning catalog…"):
            msg = refresh_from_linkedin()
        catalog.clear()  # drop the cached dataframe so the new file is picked up
        ss.catalog_msg = msg
        st.rerun()
    if ss.get("catalog_msg"):
        st.caption(ss.catalog_msg)


# ================================================================ EMPLOYEE VIEW
def employee_view():
    st.title("Your personal learning path")
    st.caption("Built from what you've actually done, aimed at the role or client you want next.")

    # ---------- Step 1: experience
    st.subheader("1 · Your experience")
    src = st.radio("Source", ["Sample employee", "Upload resume", "Paste text"], horizontal=True)
    text, person = "", ""
    if src == "Sample employee":
        choice = st.selectbox("Sample employee", list(personas()))
        text, person = (DATA / "personas" / personas()[choice]).read_text(encoding="utf-8"), choice.split(" — ")[0]
        with st.expander("View resume"):
            st.text(text)
    elif src == "Upload resume":
        f = st.file_uploader("Resume (PDF, DOCX or TXT)", type=["pdf", "docx", "txt"])
        if f:
            text, person = read_upload(f), Path(f.name).stem
    else:
        text = st.text_area("Paste your resume, project history and skills", height=180)
        person = "You"

    consent = st.checkbox("I agree to SkillPath AI using this information to build my own learning plan.")
    if st.button("Build my skill profile", type="primary", disabled=not (text.strip() and consent)):
        with st.spinner("Reading your experience…"):
            profile, how = cached_profile(text, ai_on)
        ss.profile_df, ss.person = profile_to_df(profile), person
        reset_completions()
        ss.profile_src, ss.editor_v = how, ss.editor_v + 1

    if ss.profile_df is None:
        st.info("Pick a sample employee, tick consent and build the profile to start.")
        return

    st.markdown(f"**{ss.person}'s skill profile** · "
                f"{'extracted by AI' if ss.get('profile_src') == 'ai' else 'extracted by rules (offline)'} · "
                "review and correct it — you stay in control.")
    n_rows = len(ss.profile_df)
    all_in = bool(n_rows) and bool(ss.profile_df["Include"].all())
    choose_all = st.checkbox(
        "Select all skills", value=all_in, key=f"select_all_{ss.editor_v}", disabled=not n_rows,
        help="Tick to count every skill below, untick to clear them all. "
             "Only ticked skills are used for your gap and plan.")
    if n_rows and choose_all != all_in:
        ss.profile_df = ss.profile_df.assign(Include=choose_all)
        ss.editor_v += 1
        st.rerun()

    edited = st.data_editor(
        ss.profile_df, key=f"editor_{ss.editor_v}", num_rows="dynamic", width="stretch", hide_index=True,
        column_config={
            "Include": st.column_config.CheckboxColumn(help="Count this skill towards your gap and plan",
                                                       default=True, width="small"),
            "Skill": st.column_config.SelectboxColumn(options=sorted(NAME_TO_ID), required=True, width="medium"),
            "Level": st.column_config.SelectboxColumn(options=list(LABEL_TO_LEVEL), required=True, width="small"),
            "Inferred": st.column_config.CheckboxColumn(help="Not stated directly; inferred from related experience",
                                                        width="small"),
            "Evidence": st.column_config.TextColumn(width="large"),
        },
    )
    base = df_to_levels(edited)
    inferred_n = int(edited[edited["Include"].fillna(False)]["Inferred"].sum()) if len(edited) else 0
    st.caption(f"{len(base)} of {len(edited)} skills included · {inferred_n} inferred from related experience")
    if not base:
        st.warning("No skills are ticked, so the plan below assumes you are starting from scratch.")

    # ---------- Step 2: target
    st.subheader("2 · Your target role or client")
    tsrc = st.radio("Target", ["Choose a role", "Paste a job description or client tech stack"], horizontal=True)
    all_targets = targets() + ss.custom_targets
    if tsrc == "Choose a role":
        titles = [t["title"] for t in all_targets]
        t = all_targets[st.selectbox("Target role", range(len(titles)), format_func=lambda i: titles[i])]
        st.caption(t.get("description", ""))
        set_target(t)
    else:
        jd_title = st.text_input("Role or client name", "My target role")
        jd = st.text_area("Job description or client tech stack", height=160)
        if st.button("Analyse target", disabled=not jd.strip()):
            with st.spinner("Working out what the role needs…"):
                skills, how = cached_target(jd, ai_on)
            if not skills:
                st.error("No known skills found in that text. Try adding more detail.")
            else:
                t = {"title": jd_title, "description": f"Extracted by {'AI' if how == 'ai' else 'rules'}",
                     "skills": skills}
                ss.custom_targets = [x for x in ss.custom_targets if x["title"] != jd_title] + [t]
                ss.target = t
                reset_completions()
        if not ss.target or ss.target not in ss.custom_targets:
            st.info("Analyse a target to continue, or choose a role above.")
            return
    target = ss.target
    req = target["skills"]

    # ---------- Step 3: gap + plan
    st.subheader("3 · Your gap and your plan")
    hours = st.slider("Hours you can spend learning each week", 2, 15, 6)
    steps = build_path(base, req, catalog(), hours, ss.completed)
    now = apply_completions(base, steps)
    start_score, now_score = readiness(base, req), readiness(now, req)
    end_score = readiness(apply_completions(base, [dict(s, done=True) for s in steps]), req)
    generic = build_path({}, req, catalog(), hours)
    gaps = gap_analysis(now, req)
    have_n = int((gap_analysis(base, req)["Status"] == "Have").sum())

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Readiness now", f"{now_score}/100", delta=f"+{now_score - start_score}" if now_score > start_score else None)
    c2.metric("Readiness when plan is done", f"{end_score}/100")
    c3.metric("Your plan", f"{len(steps)} courses · {sum(s['hours'] for s in steps):g} h",
              help="Only courses for skills you don't yet have at the needed level")
    saved = sum(s["hours"] for s in generic) - sum(s["hours"] for s in steps)
    c4.metric("Saved vs generic path", f"{saved:g} h",
              help=f"A one-size-fits-all path for this role is {len(generic)} courses / "
                   f"{sum(s['hours'] for s in generic):g} h. You already meet {have_n} of {len(req)} required skills.")
    st.progress(now_score / 100, text=f"Ready for {target['title']}: {now_score}%")

    g1, g2 = st.columns([3, 2])
    with g1:
        st.markdown("**Skill gap**")
        show = gaps[["Skill", "Importance", "You", "Needed", "Status"]]
        st.dataframe(
            show.style.map(lambda v: {"Have": "color:#1a7f37;font-weight:600", "Partial": "color:#9a6700;font-weight:600",
                                      "Missing": "color:#cf222e;font-weight:600"}.get(v, ""), subset=["Status"]),
            hide_index=True, width="stretch", height=min(38 * (len(show) + 1), 520))
    with g2:
        st.markdown("**How the readiness score is built**")
        bd = readiness_breakdown(now, req).sort_values("Max points")
        fig = px.bar(bd, x="Earned", y="Skill", orientation="h", color_discrete_sequence=[BAR],
                     hover_data={"Max points": True})
        fig.add_scatter(x=bd["Max points"], y=bd["Skill"], mode="markers", marker=dict(symbol="line-ns-open", size=14,
                        color="#57606a"), name="Max points", hovertemplate="%{y}: max %{x}<extra></extra>")
        fig.update_layout(height=min(30 * len(bd) + 80, 520), margin=dict(l=0, r=8, t=8, b=0), showlegend=False,
                          xaxis_title="Points (bar = earned, tick = max)", yaxis_title=None, bargap=0.35)
        st.plotly_chart(fig, width="stretch")

    if not steps:
        st.success("You already meet every requirement for this role. 🎉")
        return

    with st.spinner("Writing your plan notes…"):
        reasons, how = cached_reasons(ss.person, target["title"],
                                      json.dumps([{k: s[k] for k in ("course_id", "title", "skill_name", "level",
                                                                     "level_label", "from_level", "from_label",
                                                                     "gap_status")} for s in steps]), ai_on)
    st.divider()

    def toggle(course_id: str):
        ss.completed.symmetric_difference_update({course_id})
        st.rerun()

    roadmap.render(ss.person, target["title"], steps, reasons, hours, now_score, toggle)

    # ---------- Step 4: keeps adapting
    st.subheader("4 · New project experience")
    st.caption("Started new work? Add it and your profile, score and plan update.")
    exp = st.text_area("Describe what you did", placeholder="e.g. Built a RAG chatbot with Azure OpenAI and a vector "
                                                           "database for the client's support documents.")
    if st.button("Add to my profile", disabled=not exp.strip()):
        with st.spinner("Updating your profile…"):
            new, _ = cached_profile(exp, ai_on)
        merged = dict(base)
        for s in new:
            merged[s["id"]] = max(merged.get(s["id"], 0), s["level"])
        rows = {r["Skill"]: r for r in edited.to_dict("records")}
        for s in new:
            if merged[s["id"]] > base.get(s["id"], 0):
                rows[name(s["id"])] = {"Include": True, "Skill": name(s["id"]), "Level": LEVELS[merged[s["id"]]],
                                       "Inferred": bool(s.get("inferred")), "Evidence": s.get("evidence", exp[:120])}
        ss.profile_df = pd.DataFrame(list(rows.values()), columns=PROFILE_COLS)
        ss.editor_v += 1
        st.rerun()


# ================================================================ MANAGER VIEW
@st.cache_data(show_spinner=False)
def pool_profiles(ai_on: bool):
    pool = json.loads((DATA / "bench_pool.json").read_text(encoding="utf-8"))
    for p in pool:
        if "persona" in p:
            prof, _ = extract_profile((DATA / "personas" / p["persona"]).read_text(encoding="utf-8"))
            p["skills"] = profile_levels(prof)
    return pool


def manager_view():
    st.title("Bench readiness")
    st.caption("Who is closest to deployable for an open client need, and which gaps keep recurring. "
               "Decision support only: staffing decisions stay with you.")
    all_targets = targets() + ss.custom_targets
    titles = [t["title"] for t in all_targets]
    t = all_targets[st.selectbox("Open client need / role", range(len(titles)), format_func=lambda i: titles[i])]
    req = t["skills"]
    only_bench = st.toggle("Bench only", value=False)
    pool = [p for p in pool_profiles(ai_on) if not only_bench or p["bench_days"] > 0]

    rows, gap_counts = [], {}
    for p in pool:
        steps = build_path(p["skills"], req, catalog(), 6)
        g = gap_analysis(p["skills"], req)
        must_missing = g[(g["importance"] == 3) & (g["Status"] != "Have")]["Skill"].tolist()
        for _, r in g[g["Status"] != "Have"].iterrows():
            gap_counts[r["Skill"]] = gap_counts.get(r["Skill"], 0) + 1
        rows.append({"Name": p["name"], "Role": p["role"],
                     "Bench days": str(p["bench_days"]) if p["bench_days"] else "Not on bench",
                     "Readiness": readiness(p["skills"], req),
                     "Hours to ready": sum(s["hours"] for s in steps),
                     "Weeks at 6 h/wk": steps[-1]["week"] if steps else 0,
                     "Must-have gaps": ", ".join(must_missing) or "None"})
    df = pd.DataFrame(rows).sort_values("Readiness", ascending=False)

    top = df.iloc[0]
    k1, k2, k3 = st.columns(3)
    k1.metric("Closest match", top["Name"], help=f"{top['Readiness']}/100 ready")
    k1.caption(f"{top['Readiness']}/100 ready")
    k2.metric("Ready within 6 weeks", int((df["Weeks at 6 h/wk"] <= 6).sum()), help="At 6 learning hours a week")
    k3.metric("People considered", len(df))

    c1, c2 = st.columns([3, 2])
    with c1:
        st.markdown("**Readiness for this need**")
        st.dataframe(df, hide_index=True, width="stretch",
                     column_config={"Readiness": st.column_config.ProgressColumn(min_value=0, max_value=100,
                                                                                 format="%d")})
    with c2:
        st.markdown("**Most common gaps across the pool** — candidates for cohort training")
        gc = pd.DataFrame(sorted(gap_counts.items(), key=lambda x: x[1])[-10:], columns=["Skill", "People"])
        fig = px.bar(gc, x="People", y="Skill", orientation="h", color_discrete_sequence=[BAR], text="People")
        fig.update_traces(textposition="outside")
        fig.update_layout(height=40 * len(gc) + 60, margin=dict(l=0, r=8, t=8, b=0), yaxis_title=None,
                          xaxis_title="People with a gap", bargap=0.35)
        st.plotly_chart(fig, width="stretch")


# ================================================================ HOW IT WORKS
def how_view():
    st.title("How SkillPath AI works")
    st.markdown("""
1. **Understands you** — AI reads your resume and project history and maps it to a shared skill taxonomy,
   including skills you didn't list (marked *inferred*, with evidence). You review and edit it.
2. **Understands the target** — pick a role or paste a job description / client tech stack; AI extracts
   the skills and levels it needs.
3. **Finds the gap** — each required skill is *Have*, *Partial* or *Missing*, weighted by importance.
4. **Builds your path** — only real catalog courses, skipping what you know, prerequisites first,
   spread over the hours you have each week.
5. **Keeps adapting** — finish a course or add new project work and the readiness score and plan update.
6. **Closes the loop for managers** — readiness for open client needs and recurring gaps across the bench.

**Readiness score** = importance-weighted share of the required proficiency you already hold (0–100).
Transparent and repeatable, so it can be explained to anyone.

**Guardrails** — consent before processing; AI can only recommend courses that exist in the catalog;
every inferred skill shows its evidence; manager view is decision support, never an automatic decision;
AI calls go through the company Portkey gateway.
""")
    c = catalog()
    st.caption(f"Catalog loaded from the {catalog_source()}: {len(c)} courses across "
               f"{c['skill_id'].nunique()} skills · taxonomy: {len(SKILLS)} skills.")


{"Employee: my learning path": employee_view, "Manager: bench readiness": manager_view,
 "How it works": how_view}[page]()
