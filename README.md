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
* **AI Integration:** Three provider options:
  * **Local (Built-in, default):** `llama-cpp-python` — runs a small quantized LLM in-process, no server or API key needed. Model (`Qwen2-0.5B-Instruct-GGUF`, ~400MB) downloaded on first use via `huggingface-hub` to `~/.understandup/models/`.
  * **Ollama:** Local server — requires separate install but supports larger models.
  * **OpenAI:** Cloud — requires API key.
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
* [x] **AI Provider Selection:** Local (built-in, default), Ollama, and OpenAI with provider-specific UI (download button, help text).
* [x] **Local LLM:** In-process inference via `llama-cpp-python` with automatic model download (`understandup/llm_local.py`).
* [x] **Management Views:** Simple CRUD tables/forms to:
  * [x] Add/Remove **Repositories** (e.g., `facebook/react`).
  * [x] Add/Remove **Developers** and link them to their GitHub usernames.
* [x] **Data Models:** Peewee ORM models with SQLite backend (`understandup/models.py`).
* [x] **UI Scaffolding:** Flet app with NavigationRail (Dashboard, Developers, Repositories, Settings).
* [x] **Quality Tooling:** Ruff linting/formatting, mypy type checking, pytest test suite.
* [x] **CI Pipeline:** GitHub Actions workflow (`.github/workflows/ci.yml`).

### Phase 2: The Data Engine -- COMPLETE

* [x] **Sync Logic:** `understandup/sync.py` — iterates all tracked Repositories, fetches closed PRs from GitHub sorted by most recently updated, filters to merged PRs within the time window authored by tracked Developers. Early exit optimization stops API pagination once PRs are older than the cutoff.
* [x] **Persistence:** New PRs are inserted into SQLite; duplicates are skipped via the `github_id` unique constraint. `Repository.last_synced_at` is updated after each successful sync.
* [x] **Tests:** 23 new tests covering sync_repo, sync_all, deduplication, early exit, error handling, and mixed PR scenarios (53 total).

### Phase 3: AI Summarization -- COMPLETE

* [x] **Summarizer:** `understandup/summarizer.py` — for each developer with merged PRs, sends a combined text of their PR titles and descriptions to the configured LLM provider (Local, Ollama, or OpenAI). Routes completions through `llama-cpp-python` (local) or `litellm` (Ollama/OpenAI).
* [x] **Prompt Strategy:** System + user message pattern: "Summarize the technical progress made by [Dev Name] in the following PRs into a concise 2-sentence update for a Product Manager."
* [x] **Batch Processing:** `summarize_all()` finds all unsummarized PRs from the last 7 days, groups by developer, generates summaries, and stores them on each PR's `ai_summary` field.
* [x] **Tests:** 20 new tests covering prompt construction, PR grouping, completion routing, error handling, and batch summarization (73 total).

### Phase 4: Main Dashboard (Flet UI) -- COMPLETE

* [x] **Daily View:** A vertical list of developers with recent merged PR activity (last 24 hours).
* [x] **Activity Cards:** Each card displays the developer's name, their AI-generated summary, PR count, and a collapsible list of PR links.
* [x] **Refresh Button:** Triggers sync (fetches new PRs from GitHub) followed by AI summarization, with status feedback in the UI. Runs in a background thread to keep the UI responsive.
* [x] **Empty State:** Friendly placeholder when no recent activity exists, guiding users to configure repos/devs and click Refresh.
* [x] **Tests:** 20 new dashboard tests covering data helpers, UI builders, and view construction (93 total).

### Phase 5: State Management & UX Polish -- COMPLETE

* [x] **View Caching:** All 4 views are built once at startup and cached in `app.py`. Tab switches swap cached views instead of rebuilding from scratch, preserving in-flight state (e.g., model downloads, text input).
* [x] **`on_activate` Hooks:** Dashboard, Developers, and Repositories views expose an `on_activate` callback that auto-refreshes data lists on tab switch. Settings has no hook to preserve exact UI state.
* [x] **Dashboard Refresh UX:** Added `ProgressBar` (hidden by default) that appears during refresh. Refresh button disables during operation to prevent double-clicks. Multi-step status messages: "Syncing PRs..." -> per-repo results -> "Generating summaries..." -> per-developer progress ("Summarizing 1/3: Alice...") -> final done message.
* [x] **`on_progress` Callback:** `summarize_all()` accepts an optional `on_progress: Callable[[str], None]` parameter for real-time per-developer progress updates during summarization.
* [x] **Clickable PR Links:** PR titles are now `TextButton` controls that open the GitHub PR URL in the browser via `page.launch_url()`.
* [x] **Tests:** 7 new tests (24 dashboard + 22 summarizer), bringing the total to 100.

## 5. Getting Started

### Prerequisites

- **Python 3.13** — install via [python.org](https://www.python.org/downloads/) or your package manager
- **uv** — install via `curl -LsSf https://astral.sh/uv/install.sh | sh` (see [uv docs](https://docs.astral.sh/uv/getting-started/installation/))

### Setup

```bash
# Clone the repo
git clone <your-repo-url>
cd understandup

# Install all dependencies (creates .venv automatically)
uv sync
```

### AI Setup

UnderStandup defaults to **Local (Built-in)** AI — everything runs in-process on your machine. No server, no API keys, no cloud accounts needed.

On first use, click **Download Model** in the Settings view. This downloads a small quantized model (~400MB) to `~/.understandup/models/`. After that, AI summarization works offline.

#### Alternative: Ollama (for larger models)

If you want to use bigger, more capable models, you can switch to Ollama in Settings:

```bash
# Install Ollama
brew install ollama

# Start the Ollama server (runs in background on port 11434)
ollama serve

# Pull a model (in a separate terminal)
ollama pull mistral
```

Other good models to try: `llama3.2`, `phi3`, `gemma2`. You can change the model in the Settings view inside the app.

#### Alternative: OpenAI (cloud)

If you'd rather use **OpenAI**, switch the provider in Settings and enter your API key — no local model download needed.

### Run the App

```bash
# Launch the desktop application
uv run python main.py
```

The first launch will download the Flet desktop runtime (~50MB, one-time). A native window will open with the NavigationRail on the left — click through Dashboard, Developers, Repositories, and Settings.

### Run with Hot Reload (Development)

```bash
# Auto-restarts on file changes — great for development
uv run flet run main.py
```

### Run the Tests

```bash
# Quick run
uv run pytest

# Verbose output
uv run pytest -v
```

### Run All Quality Checks

Run the same checks that CI enforces on every push:

```bash
# Lint
uv run ruff check .

# Format check (fails if files need formatting)
uv run ruff format --check .

# Auto-format (fixes formatting in-place)
uv run ruff format .

# Type check
uv run mypy understandup/

# Tests
uv run pytest -v
```

Or run them all in one shot:

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy understandup/ && uv run pytest -v
```

### Build a Desktop Binary (Optional)

Flet can package the app into a standalone desktop binary:

```bash
# Build for macOS
uv run flet build macos

# Build for Linux
uv run flet build linux

# Build for Windows
uv run flet build windows
```

The output will be in the `build/` directory (which is gitignored).

## 6. Project Structure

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
│   ├── llm_local.py              # Local LLM download + in-process inference
│   ├── sync.py                   # GitHub PR sync service (Phase 2)
│   ├── summarizer.py             # AI summarization service (Phase 3)
│   ├── app.py                    # Flet app shell + NavigationRail + view caching
│   └── views/
│       ├── __init__.py
│       ├── dashboard_view.py     # Daily activity dashboard (Phase 4)
│       ├── settings_view.py      # GitHub PAT + AI provider config
│       ├── repositories_view.py  # CRUD for repos
│       └── developers_view.py    # CRUD for developers
└── tests/
    ├── __init__.py
    ├── conftest.py               # In-memory DB fixture
    ├── test_models.py            # Model CRUD + constraint tests
    ├── test_crypto.py            # Encrypt/decrypt round-trip tests
    ├── test_llm_local.py         # Local LLM module tests
    ├── test_sync.py              # GitHub sync service tests
    ├── test_summarizer.py        # AI summarization tests
    └── test_dashboard.py         # Dashboard view tests
```

## 7. Quick Reference

| Command | Description |
|---|---|
| `uv sync` | Install all dependencies (runtime + dev) |
| `uv run python main.py` | Launch the application |
| `uv run flet run main.py` | Launch with hot reload (dev mode) |
| `uv run ruff check .` | Lint the codebase |
| `uv run ruff format .` | Auto-format the codebase |
| `uv run ruff format --check .` | Check formatting (CI mode) |
| `uv run mypy understandup/` | Run type checking |
| `uv run pytest` | Run the test suite |
| `uv run pytest -v` | Run tests with verbose output |
| `uv run flet build macos` | Build macOS desktop binary |

## 8. CI Pipeline

The GitHub Actions workflow (`.github/workflows/ci.yml`) runs on every push and PR to `master`/`main`:

1. Install `uv` and Python 3.13
2. `uv sync` -- install dependencies
3. `uv run ruff check .` -- lint
4. `uv run ruff format --check .` -- format check
5. `uv run mypy understandup/` -- type check
6. `uv run pytest -v` -- tests
