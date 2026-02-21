# Project Specification: UnderStandup

## 1. Project Overview

**UnderStandup** is a local-first desktop application for Engineering and Product Managers. It aggregates merged Pull Requests and commits from GitHub, maps them to specific developers, and uses AI to generate daily summaries of work completed.

* **Primary Goal:** Privacy-focused "standup" dashboard.
* **Target Users:** Engineering Managers and PMs.
* **Deployment:** Local execution (Desktop App).

## 2. Technical Stack

* **Language:** Python 3.13
* **UI Framework:** **Flet** (Flutter for Python)
* **ORM:** **Peewee**
* **Database:** **SQLite** (local file: `understandup.db`)
* **API Integration:** `PyGithub` (GitHub API wrapper)
* **AI Integration:** `LiteLLM` (to support both OpenAI and local Ollama/Mistral)
* **Scheduling:** `APScheduler` or a simple `asyncio` loop for background syncing.
* **Package Manager:** `uv`
* **Linting/Formatting:** `ruff`
* **Type Checking:** `mypy`
* **Testing:** `pytest`

## 3. Data Model (Peewee)

Defined in `understandup/models.py`:

```python
class Setting(BaseModel):
    key = CharField(unique=True)  # github_token, ai_provider, ai_api_key
    value = TextField()

class Repository(BaseModel):
    full_name = CharField(unique=True) # e.g. "org/repo"
    last_synced_at = DateTimeField(null=True)

class Developer(BaseModel):
    display_name = CharField()
    github_username = CharField(unique=True)

class PullRequest(BaseModel):
    repo = ForeignKeyField(Repository, backref='prs', on_delete='CASCADE')
    developer = ForeignKeyField(Developer, backref='prs', on_delete='CASCADE')
    github_id = IntegerField(unique=True)
    title = CharField()
    body = TextField(null=True)
    merged_at = DateTimeField()
    html_url = CharField()
    ai_summary = TextField(null=True)
    created_at = DateTimeField(default=datetime.datetime.now)
```

## 4. Functional Requirements

### Phase 1: Configuration & Setup -- COMPLETE

* [x] **Settings View:** A screen to input and encrypt the **GitHub Personal Access Token** and **AI API Key** (Fernet encryption via `understandup/crypto.py`).
* [x] **Management Views:** Simple CRUD tables/forms to:
  * [x] Add/Remove **Repositories** (e.g., `facebook/react`).
  * [x] Add/Remove **Developers** and link them to their GitHub usernames.
* [x] **Data Models:** Peewee ORM models with SQLite backend (`understandup/models.py`).
* [x] **UI Scaffolding:** Flet app with NavigationRail (Dashboard, Developers, Repositories, Settings).
* [x] **Quality Tooling:** Ruff linting/formatting, mypy type checking, pytest test suite.
* [x] **CI Pipeline:** GitHub Actions workflow (`.github/workflows/ci.yml`).

### Phase 2: The Data Engine -- PENDING

* [ ] **Sync Logic:** A service that iterates through all tracked Repositories, finds PRs merged in the last `X` hours, and filters them by the GitHub usernames in the Developer table.
* [ ] **Persistence:** Store new PRs in SQLite; avoid duplicates using `github_id`.

### Phase 3: AI Summarization -- PENDING

* [ ] **Summarizer:** For each developer with merged PRs, send a combined text of their PR titles and descriptions to an LLM.
* [ ] **Prompt Strategy:** "Summarize the technical progress made by [Dev Name] in the following PRs into a concise 2-sentence update for a Product Manager."

### Phase 4: Main Dashboard (Flet UI) -- PENDING

* [ ] **Daily View:** A vertical list of Developers.
* [ ] **Activity Cards:** Each card displays the Developer's name, their AI-generated summary for the last 24h, and a small expandable list of the raw PR links.

## 5. Project Structure

```
understandup/
├── .github/workflows/ci.yml      # GitHub Actions CI pipeline
├── .gitignore
├── .python-version                # Python 3.13
├── pyproject.toml                 # Dependencies + ruff/mypy/pytest config
├── uv.lock                       # Lockfile (uv)
├── README.md                     # This file (project spec + status)
├── main.py                       # Entry point: launches the Flet app
├── understandup/
│   ├── __init__.py
│   ├── models.py                 # Peewee models + DB init
│   ├── crypto.py                 # Fernet encrypt/decrypt helpers
│   ├── app.py                    # Flet app shell + NavigationRail
│   └── views/
│       ├── __init__.py
│       ├── dashboard_view.py     # Placeholder (Phase 2)
│       ├── settings_view.py      # GitHub PAT + AI key forms
│       ├── repositories_view.py  # CRUD for repos
│       └── developers_view.py    # CRUD for developers
└── tests/
    ├── __init__.py
    ├── conftest.py               # In-memory DB fixture
    ├── test_models.py            # Model CRUD + constraint tests
    └── test_crypto.py            # Encrypt/decrypt round-trip tests
```

## 6. Development Commands

All commands use `uv run` to execute within the managed virtual environment:

| Command | Description |
|---|---|
| `uv sync` | Install all dependencies (runtime + dev) |
| `uv run python main.py` | Launch the application |
| `uv run ruff check .` | Lint the codebase |
| `uv run ruff format .` | Auto-format the codebase |
| `uv run ruff format --check .` | Check formatting (CI mode) |
| `uv run mypy understandup/` | Run type checking |
| `uv run pytest` | Run the test suite |
| `uv run pytest -v` | Run tests with verbose output |

## 7. CI Pipeline

The GitHub Actions workflow (`.github/workflows/ci.yml`) runs on every push and PR to `master`/`main`:

1. Install `uv` and Python 3.13
2. `uv sync` -- install dependencies
3. `uv run ruff check .` -- lint
4. `uv run ruff format --check .` -- format check
5. `uv run mypy understandup/` -- type check
6. `uv run pytest -v` -- tests
