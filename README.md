# SkillPath AI: Perficient Hackathon prototype

SkillPath AI is a personalized, role-targeted learning navigator built on LinkedIn Learning. It reads an employee's experience, compares it with a target role or client, and builds a plan with only the courses that person needs. It also shows a readiness score and gives managers a view of bench readiness.

## Run it locally (about 2 minutes)

```bash
cd skillpath
python -m venv .venv
# Windows: .venv\Scripts\activate    Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501. With no key set, it runs in **offline demo mode** and uses rule-based extraction, so the demo never depends on Wi-Fi.

## Turn on AI through the company Portkey gateway

1. Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`.
2. Fill in `PORTKEY_API_KEY`. Then add one of `PORTKEY_PROVIDER`, `PORTKEY_VIRTUAL_KEY` or `PORTKEY_CONFIG`, whichever your Portkey admin gave you.
3. Set `LLM_MODEL` to a model your gateway allows.
4. Restart the app. The sidebar should show "AI mode: company Portkey gateway".

You can also set the same names as environment variables. If an AI call fails, the app falls back to offline mode and shows the error in the sidebar.

## Turn on the real LinkedIn Learning catalog

Until credentials are set, the app uses the sample catalog, so nothing below blocks a demo.

1. Get LinkedIn Learning Content API credentials (client id + secret, 2-legged OAuth, scope `r_learningapi`).
2. Put `LIL_CLIENT_ID` and `LIL_CLIENT_SECRET` in `.streamlit/secrets.toml` or the environment.
3. Restart the app and click **Refresh courses from LinkedIn Learning** in the sidebar, or run:

```bash
python -m core.linkedin --refresh
```

That writes `data/catalog_linkedin.csv`, which the app prefers over the sample from then on. Delete
that file to go back to the sample. It is gitignored: it is company content, so don't commit it.

Courses are kept only when they map onto the skill taxonomy (by LinkedIn's skill classifications,
falling back to the title), so the planner can never recommend a course it can't justify. A pull that
fails or maps nothing leaves the current catalog in place and reports why in the sidebar.

If a pull keeps 0 courses, your tenant's response shape differs from the default. Run:

```bash
python -m core.linkedin --probe    # prints one raw asset + how it mapped
```

and adjust `_asset_to_row` in `core/linkedin.py` to match. The field paths there follow the public
Content API shape and are the one part worth checking against your tenant's docs.

## Host it free

Use **Streamlit Community Cloud**:

1. Push the folder to a GitHub repo, without `secrets.toml`.
2. On share.streamlit.io, choose New app, select the repo and set `app.py` as the main file.
3. Paste your secrets under Settings → Secrets.

Check with your manager before putting the company Portkey key on an external host. If that isn't allowed, run the demo locally or host it in offline mode.

## Demo script (2 minutes)

1. **Problem (15 s):** everyone gets the same LinkedIn Learning path, whatever they already know.
2. **Fresher (30 s):** choose Priya, tick consent, build the profile. Show the inferred skills and the evidence behind them. Pick *GenAI Data Engineer*, then point to the gap list, the week-by-week path, and the hours saved compared with a generic path.
3. **Bench (30 s):** switch to Rahul. He already meets most data skills, so his plan is mostly GenAI and Azure courses. Tick two courses and watch the readiness score rise.
4. **Senior (20 s):** switch to Ananya and target *GenAI Solution Architect*. She gets an advanced, promotion-focused plan, not a beginner one. Add new project work in step 4 ("Built a RAG chatbot with Azure OpenAI…") and the score jumps.
5. **Manager (20 s):** open the Manager view. It shows who is closest to deployable for the client need and which gaps recur across the bench, which tells you what cohort training to run.
6. **Close (5 s):** it runs on the platform we already pay for, with no new content — AI through the
   company Portkey gateway, courses from the LinkedIn Learning catalog.

## Project layout

| Path | What it is |
|---|---|
| `app.py` | Streamlit UI: employee view, manager view, how it works |
| `core/config.py` | Reads settings from environment variables or Streamlit secrets |
| `core/llm.py` | Portkey client and JSON helper, with offline fallback |
| `core/linkedin.py` | LinkedIn Learning Content API client: pulls courses and maps them to the taxonomy |
| `core/extract.py` | Extracts skills from a resume or job description (AI, with a rules fallback) and writes the plan explanations |
| `core/engine.py` | Gap analysis, prerequisite-ordered course path, readiness score |
| `core/taxonomy.py` | Shared skill taxonomy (~50 skills), prerequisites, implied skills |
| `core/catalog.py` | Loads the course catalog: live LinkedIn pull if present, else the sample |
| `data/catalog.csv` | **Sample** catalog with illustrative titles, used until the LinkedIn Learning key is in. Columns: `course_id,title,skill_id,level,hours,url` |
| `data/catalog_linkedin.csv` | Live pull from the LinkedIn Learning API (gitignored, created on refresh). Preferred over the sample when present |
| `data/targets.json` | 3 sample target roles |
| `data/personas/` | 3 synthetic resumes: fresher, bench consultant, senior |
| `data/bench_pool.json` | Synthetic bench pool for the manager view |

All people and data here are synthetic. Don't load real employee data until you have approval.

## Readiness score

The score is the importance-weighted share of the required proficiency the person already holds, from 0 to 100. Must-have skills weigh 3, important skills 2, and nice-to-haves 1. Each skill counts as min(your level, needed level) ÷ needed level.
