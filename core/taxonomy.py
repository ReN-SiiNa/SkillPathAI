"""Shared skill taxonomy.

Every skill the app reasons about lives here, so a resume, a job description and the
course catalog are all mapped onto the same names. L&D would own this list in production.

Levels: 0 = none, 1 = beginner, 2 = intermediate, 3 = advanced.
"""

LEVELS = {0: "None", 1: "Beginner", 2: "Intermediate", 3: "Advanced"}

# id, display name, category, aliases (lower-case, matched in text), prerequisites (ids)
_RAW = [
    # Programming
    ("python", "Python", "Programming", ["python", "pandas", "numpy"], []),
    ("java", "Java", "Programming", ["java", "j2ee"], []),
    ("javascript", "JavaScript", "Programming", ["javascript", "js", "es6", "node.js", "nodejs"], []),
    ("typescript", "TypeScript", "Programming", ["typescript"], ["javascript"]),
    ("csharp", "C# / .NET", "Programming", ["c#", ".net", "dotnet", "asp.net"], []),
    ("sql", "SQL", "Data", ["sql", "t-sql", "pl/sql", "mysql", "postgresql", "postgres", "sql server", "oracle db"], []),
    # Web / app
    ("react", "React", "Web & App", ["react", "reactjs", "react.js"], ["javascript"]),
    ("angular", "Angular", "Web & App", ["angular"], ["typescript"]),
    ("spring", "Spring Boot", "Web & App", ["spring boot", "spring"], ["java"]),
    ("rest_api", "REST API design", "Web & App", ["rest api", "restful", "rest apis", "api design", "fastapi", "flask"], []),
    ("microservices", "Microservices", "Architecture", ["microservices", "microservice"], ["rest_api"]),
    # Data engineering
    ("data_modeling", "Data modeling", "Data", ["data modeling", "data modelling", "star schema", "dimensional modeling"], ["sql"]),
    ("etl", "ETL / data pipelines", "Data", ["etl", "elt", "data pipeline", "data pipelines", "informatica", "ssis", "talend"], ["sql"]),
    ("spark", "Apache Spark / PySpark", "Data", ["spark", "pyspark", "apache spark"], ["python", "sql"]),
    ("airflow", "Apache Airflow", "Data", ["airflow"], ["python"]),
    ("databricks", "Databricks", "Data", ["databricks", "delta lake"], ["spark"]),
    ("snowflake", "Snowflake", "Data", ["snowflake"], ["sql"]),
    ("adf", "Azure Data Factory", "Data", ["azure data factory", "adf"], ["etl"]),
    ("power_bi", "Power BI", "Analytics", ["power bi", "powerbi", "dax"], ["sql"]),
    ("tableau", "Tableau", "Analytics", ["tableau"], []),
    ("data_analysis", "Data analysis", "Analytics", ["data analysis", "analytics", "excel", "exploratory data analysis"], []),
    # Cloud & DevOps
    ("azure", "Microsoft Azure", "Cloud", ["azure"], []),
    ("aws", "AWS", "Cloud", ["aws", "amazon web services", "aws glue", "s3", "lambda", "ec2", "redshift"], []),
    ("gcp", "Google Cloud", "Cloud", ["gcp", "google cloud", "bigquery"], []),
    ("docker", "Docker", "DevOps", ["docker", "containers"], []),
    ("kubernetes", "Kubernetes", "DevOps", ["kubernetes", "k8s", "aks", "eks"], ["docker"]),
    ("cicd", "CI/CD", "DevOps", ["ci/cd", "cicd", "jenkins", "github actions", "azure devops", "gitlab ci"], ["git"]),
    ("git", "Git", "DevOps", ["git", "github", "gitlab", "bitbucket"], []),
    ("terraform", "Terraform / IaC", "DevOps", ["terraform", "infrastructure as code", "iac", "bicep"], []),
    # AI / ML
    ("ml", "Machine learning", "AI", ["machine learning", "scikit-learn", "sklearn", "regression", "classification"], ["python"]),
    ("deep_learning", "Deep learning", "AI", ["deep learning", "neural network", "neural networks", "tensorflow", "pytorch"], ["ml"]),
    ("genai", "Generative AI fundamentals", "AI", ["generative ai", "genai", "gen ai", "llm", "llms", "large language model", "chatgpt", "gpt"], []),
    ("prompt_eng", "Prompt engineering", "AI", ["prompt engineering", "prompting", "prompts"], ["genai"]),
    ("rag", "RAG & vector search", "AI", ["rag", "retrieval augmented", "retrieval-augmented", "vector database", "vector search", "embeddings", "langchain", "llamaindex"], ["genai", "python"]),
    ("azure_openai", "Azure OpenAI / AI services", "AI", ["azure openai", "azure ai", "cognitive services", "openai api"], ["genai", "azure"]),
    ("mlops", "MLOps", "AI", ["mlops", "mlflow", "model deployment"], ["ml", "cicd"]),
    ("responsible_ai", "Responsible AI", "AI", ["responsible ai", "ai ethics", "ai governance"], ["genai"]),
    # Platforms
    ("salesforce", "Salesforce", "Platforms", ["salesforce", "sfdc", "apex", "lightning"], []),
    ("sitecore", "Sitecore / Optimizely", "Platforms", ["sitecore", "optimizely", "adobe experience manager", "aem"], []),
    # Testing
    ("testing", "Test automation", "Quality", ["test automation", "selenium", "pytest", "junit", "cypress", "unit testing"], []),
    # Ways of working
    ("agile", "Agile / Scrum", "Delivery", ["agile", "scrum", "kanban", "jira", "sprint"], []),
    ("solution_arch", "Solution architecture", "Architecture", ["solution architecture", "solution architect", "architecture design", "system design"], ["microservices"]),
    ("cloud_arch", "Cloud architecture", "Architecture", ["cloud architecture", "well-architected", "landing zone"], ["azure"]),
    ("client_comm", "Client communication", "Consulting", ["client communication", "client-facing", "client facing", "stakeholder management", "stakeholders", "presentations"], []),
    ("leadership", "Team leadership", "Consulting", ["team lead", "led a team", "leading a team", "mentoring", "mentored", "managed a team", "tech lead"], []),
    ("presales", "Pre-sales & solutioning", "Consulting", ["pre-sales", "presales", "rfp", "proposal", "solutioning"], ["client_comm"]),
    ("ai_strategy", "AI strategy & use-case design", "Consulting", ["ai strategy", "use case", "use-case", "ai roadmap", "ai adoption"], ["genai"]),
]

SKILLS = {
    sid: {"id": sid, "name": name, "category": cat, "aliases": aliases, "prereqs": prereqs}
    for sid, name, cat, aliases, prereqs in _RAW
}

# Skills that imply other skills, used to surface "inferred" skills the person didn't list.
# (if you have X at level L, you very likely have Y at least at level min(L, cap))
IMPLIES = {
    "spark": [("python", 2), ("sql", 2)],
    "databricks": [("spark", 2)],
    "pyspark": [("python", 2)],
    "adf": [("azure", 1), ("etl", 2)],
    "airflow": [("python", 2), ("etl", 1)],
    "rag": [("genai", 2), ("prompt_eng", 1)],
    "azure_openai": [("genai", 2), ("azure", 1)],
    "spring": [("java", 2), ("rest_api", 1)],
    "microservices": [("rest_api", 2)],
    "kubernetes": [("docker", 2)],
    "cicd": [("git", 2)],
    "react": [("javascript", 2)],
    "angular": [("typescript", 1), ("javascript", 2)],
    "power_bi": [("data_analysis", 2)],
    "deep_learning": [("ml", 2), ("python", 2)],
    "mlops": [("ml", 1)],
    "snowflake": [("sql", 2)],
    "solution_arch": [("client_comm", 1)],
    "presales": [("client_comm", 2)],
}


def name(sid: str) -> str:
    return SKILLS[sid]["name"] if sid in SKILLS else sid


def taxonomy_prompt_list() -> str:
    """Compact list of id: name for LLM prompts."""
    return "\n".join(f"{s['id']}: {s['name']}" for s in SKILLS.values())
