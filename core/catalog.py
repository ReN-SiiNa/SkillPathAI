"""Course catalog.

Three sources, in order of preference:
  1. data/catalog_linkedin.csv  a live pull from the LinkedIn Learning Content API
     (see core/linkedin.py; written by the sidebar refresh or `python -m core.linkedin --refresh`)
  2. data/catalog.csv           your own export, if you drop one in with these columns
  3. a generated SAMPLE catalog with illustrative titles, so the demo runs with no key at all

Columns: course_id, title, skill_id, level, hours, url
"""
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd

from .taxonomy import SKILLS

DATA = Path(__file__).resolve().parent.parent / "data"
CATALOG_PATH = DATA / "catalog.csv"           # sample / manual export
LIVE_PATH = DATA / "catalog_linkedin.csv"     # live pull from the LinkedIn Learning API

_TEMPLATES = {
    1: ["{n} Essential Training", "Getting Started with {n}"],
    2: ["{n}: Hands-On Projects", "Intermediate {n}"],
    3: ["Advanced {n}", "{n} for Experienced Practitioners"],
}
_HOURS = {1: [1.5, 2.0, 2.5], 2: [2.5, 3.0, 3.5], 3: [3.0, 4.0, 4.5]}


# Course-friendly topic names (skill names are written for tagging, not titles)
TOPIC = {
    "csharp": "C# and .NET", "rest_api": "REST API Design", "data_modeling": "Data Modeling",
    "etl": "Data Pipelines and ETL", "spark": "Apache Spark with PySpark", "airflow": "Apache Airflow",
    "adf": "Azure Data Factory", "data_analysis": "Data Analysis", "cicd": "CI/CD Pipelines",
    "terraform": "Terraform and Infrastructure as Code", "ml": "Machine Learning", "deep_learning": "Deep Learning",
    "genai": "Generative AI", "prompt_eng": "Prompt Engineering", "rag": "RAG and Vector Search",
    "azure_openai": "Azure OpenAI Service", "responsible_ai": "Responsible AI", "testing": "Test Automation",
    "agile": "Agile and Scrum", "solution_arch": "Solution Architecture", "cloud_arch": "Cloud Architecture",
    "client_comm": "Client Communication", "leadership": "Technical Leadership", "presales": "Pre-Sales Solutioning",
    "ai_strategy": "AI Strategy and Use-Case Design", "sitecore": "Sitecore", "azure": "Microsoft Azure",
}


def _search_url(title: str) -> str:
    # Opens a LinkedIn Learning search for the title, so the link works for any catalog.
    return f"https://www.linkedin.com/learning/search?keywords={quote_plus(title)}"


def build_sample_catalog() -> pd.DataFrame:
    rows, n = [], 0
    for i, s in enumerate(SKILLS.values()):
        for level in (1, 2, 3):
            # one or two courses per level, varied deterministically
            count = 2 if (i + level) % 3 == 0 else 1
            for k in range(count):
                n += 1
                title = _TEMPLATES[level][k].format(n=TOPIC.get(s["id"], s["name"]))
                hours = _HOURS[level][(i + k) % 3]
                rows.append({
                    "course_id": f"C{n:04d}",
                    "title": title,
                    "skill_id": s["id"],
                    "level": level,
                    "hours": hours,
                    "url": _search_url(title),
                })
    return pd.DataFrame(rows)


def catalog_path() -> Path:
    """The file load_catalog() will read: a live LinkedIn pull if we have one, else the sample."""
    if LIVE_PATH.exists():
        return LIVE_PATH
    if not CATALOG_PATH.exists():
        CATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        build_sample_catalog().to_csv(CATALOG_PATH, index=False)
    return CATALOG_PATH


def catalog_source() -> str:
    return "LinkedIn Learning API" if LIVE_PATH.exists() else "sample catalog"


def save_live_catalog(df: pd.DataFrame) -> Path:
    """Store a live pull. Written only when it is usable, so a bad pull can't break the demo."""
    LIVE_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(LIVE_PATH, index=False)
    return LIVE_PATH


def refresh_from_linkedin(max_assets: int = 0) -> str:
    """Pull the live catalog and keep it if it is usable. Returns a message for the UI."""
    from . import linkedin
    df, msg = linkedin.fetch_catalog(max_assets)
    df = df[df["skill_id"].isin(SKILLS)] if not df.empty else df
    if df.empty:
        return msg + " Keeping the current catalog."
    save_live_catalog(df)
    return msg


def load_catalog() -> pd.DataFrame:
    df = pd.read_csv(catalog_path())
    df["level"] = df["level"].astype(int)
    df["hours"] = df["hours"].astype(float)
    return df[df["skill_id"].isin(SKILLS)]  # grounding: only skills we know
