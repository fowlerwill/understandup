"""Settings view — manage GitHub PAT and AI configuration."""

from __future__ import annotations

import threading
from typing import Any

import flet as ft

from understandup.crypto import decrypt, encrypt
from understandup.llm_local import (
    DEFAULT_FILENAME,
    download_model,
    get_model_path,
    is_model_downloaded,
)
from understandup.models import Setting

# Providers that run locally and don't need an API key
_LOCAL_PROVIDERS = {"local", "ollama"}

# Providers where the model field is read-only / auto-managed
_BUILTIN_MODEL_PROVIDERS = {"local"}

_DEFAULT_MODELS: dict[str, str] = {
    "local": DEFAULT_FILENAME,
    "ollama": "mistral",
    "openai": "gpt-4o-mini",
}


def _get_setting(key: str) -> str:
    """Get a decrypted setting value, or empty string if not found."""
    try:
        setting = Setting.get(Setting.key == key)
        return decrypt(setting.value)
    except Setting.DoesNotExist:
        return ""


def _save_setting(key: str, value: str) -> None:
    """Save an encrypted setting value (upsert)."""
    encrypted = encrypt(value)
    Setting.insert(key=key, value=encrypted).on_conflict(
        conflict_target=[Setting.key],
        update={Setting.value: encrypted},
    ).execute()


def _model_status_text() -> str:
    """Return a human-readable model status string."""
    if is_model_downloaded():
        return f"Model ready: {get_model_path().name}"
    return "Model not yet downloaded (~400MB)"


def build_settings_view(page: ft.Page) -> ft.Column:
    """Build the settings view with forms for GitHub PAT and AI configuration."""
    github_token_field = ft.TextField(
        label="GitHub Personal Access Token",
        password=True,
        can_reveal_password=True,
        value=_get_setting("github_token"),
        width=500,
        hint_text="ghp_xxxxxxxxxxxxxxxxxxxx",
    )

    github_token_help = ft.Container(
        content=ft.Column(
            controls=[
                ft.Text(
                    "How to create a token:",
                    size=13,
                    weight=ft.FontWeight.W_500,
                    color=ft.Colors.BLUE_200,
                ),
                ft.Text(
                    "1. Go to github.com > Settings > Developer settings > "
                    "Personal access tokens > Fine-grained tokens",
                    size=12,
                    color=ft.Colors.GREY_400,
                ),
                ft.Text(
                    "2. Click 'Generate new token', name it 'UnderStandup', and set an expiration",
                    size=12,
                    color=ft.Colors.GREY_400,
                ),
                ft.Text(
                    "3. Under 'Repository access', select the repos you "
                    "want to track (or 'All repositories')",
                    size=12,
                    color=ft.Colors.GREY_400,
                ),
                ft.Text(
                    "4. Under 'Permissions > Repository permissions', "
                    "grant Pull requests: Read-only",
                    size=12,
                    color=ft.Colors.GREY_400,
                ),
                ft.Text(
                    "5. Click 'Generate token' and paste it above",
                    size=12,
                    color=ft.Colors.GREY_400,
                ),
                ft.Text(
                    "Only read access to pull requests is needed. No write permissions required.",
                    size=12,
                    italic=True,
                    color=ft.Colors.GREY_500,
                ),
            ],
            spacing=2,
        ),
        padding=ft.padding.only(left=8, bottom=8),
    )

    saved_provider = _get_setting("ai_provider") or "local"
    saved_model = _get_setting("ai_model") or _DEFAULT_MODELS.get(saved_provider, "")

    # --- AI controls ---

    ai_model_field = ft.TextField(
        label="Model Name",
        value=saved_model,
        width=500,
        hint_text=_DEFAULT_MODELS.get(saved_provider, "model-name"),
        read_only=saved_provider in _BUILTIN_MODEL_PROVIDERS,
    )

    ai_api_key_field = ft.TextField(
        label="AI API Key",
        password=True,
        can_reveal_password=True,
        value=_get_setting("ai_api_key"),
        width=500,
        hint_text="sk-xxxxxxxxxxxxxxxxxxxx",
        visible=saved_provider not in _LOCAL_PROVIDERS,
    )

    # --- Local model download UI ---

    model_status = ft.Text(
        _model_status_text(),
        size=13,
        color=ft.Colors.GREEN_400 if is_model_downloaded() else ft.Colors.ORANGE_400,
    )

    download_progress = ft.ProgressBar(width=400, visible=False)

    download_button = ft.ElevatedButton(
        "Download Model" if not is_model_downloaded() else "Model Ready",
        icon=ft.Icons.DOWNLOAD if not is_model_downloaded() else ft.Icons.CHECK_CIRCLE,
        disabled=is_model_downloaded(),
    )

    local_help = ft.Container(
        content=ft.Column(
            controls=[
                ft.Text(
                    "Built-in AI — runs entirely on your machine, no API key or "
                    "cloud account needed.",
                    size=13,
                    color=ft.Colors.BLUE_200,
                ),
                ft.Text(
                    "A small language model (~400MB) will be downloaded on first use.",
                    size=12,
                    color=ft.Colors.GREY_400,
                ),
                ft.Row(
                    controls=[download_button, model_status],
                    spacing=16,
                ),
                download_progress,
            ],
            spacing=8,
        ),
        visible=saved_provider == "local",
        padding=ft.padding.only(left=8),
    )

    ollama_help = ft.Container(
        content=ft.Column(
            controls=[
                ft.Text(
                    "Ollama runs AI models locally via its own server — "
                    "no API key needed, but requires a separate install.",
                    size=13,
                    color=ft.Colors.BLUE_200,
                ),
                ft.Text(
                    "Install: brew install ollama",
                    size=12,
                    color=ft.Colors.GREY_400,
                    font_family="monospace",
                ),
                ft.Text(
                    "Pull a model: ollama pull mistral",
                    size=12,
                    color=ft.Colors.GREY_400,
                    font_family="monospace",
                ),
            ],
            spacing=4,
        ),
        visible=saved_provider == "ollama",
        padding=ft.padding.only(left=8),
    )

    status_text = ft.Text("", color=ft.Colors.GREEN_400)

    def do_download(e: Any) -> None:
        """Download the local model in a background thread."""
        download_button.disabled = True
        download_button.content = "Downloading..."
        download_button.icon = ft.Icons.HOURGLASS_TOP
        download_progress.visible = True
        model_status.value = "Downloading model..."
        model_status.color = ft.Colors.BLUE_400
        page.update()

        def _download_task() -> None:
            try:
                download_model()
                download_button.content = "Model Ready"
                download_button.icon = ft.Icons.CHECK_CIRCLE
                download_progress.visible = False
                model_status.value = _model_status_text()
                model_status.color = ft.Colors.GREEN_400
            except Exception as exc:
                download_button.content = "Retry Download"
                download_button.icon = ft.Icons.ERROR_OUTLINE
                download_button.disabled = False
                download_progress.visible = False
                model_status.value = f"Download failed: {exc}"
                model_status.color = ft.Colors.RED_400
            page.update()

        thread = threading.Thread(target=_download_task, daemon=True)
        thread.start()

    download_button.on_click = do_download

    def on_provider_change(e: Any) -> None:
        """Toggle UI elements based on selected provider."""
        provider = ai_provider_dropdown.value or "local"
        is_local = provider in _LOCAL_PROVIDERS
        is_builtin = provider in _BUILTIN_MODEL_PROVIDERS

        ai_api_key_field.visible = not is_local
        local_help.visible = provider == "local"
        ollama_help.visible = provider == "ollama"
        ai_model_field.read_only = is_builtin

        # Update model default
        default_model = _DEFAULT_MODELS.get(provider, "")
        ai_model_field.hint_text = default_model
        current_model = ai_model_field.value or ""
        if not current_model or current_model in _DEFAULT_MODELS.values():
            ai_model_field.value = default_model

        page.update()

    ai_provider_dropdown = ft.Dropdown(
        label="AI Provider",
        width=500,
        value=saved_provider,
        options=[
            ft.dropdown.Option("local", "Local (Built-in — no setup needed)"),
            ft.dropdown.Option("ollama", "Ollama (Local server)"),
            ft.dropdown.Option("openai", "OpenAI"),
        ],
        on_select=on_provider_change,
    )

    def save_settings(e: Any) -> None:
        """Save all settings to the database."""
        token = github_token_field.value or ""
        provider = ai_provider_dropdown.value or "local"
        api_key = ai_api_key_field.value or ""
        model = ai_model_field.value or _DEFAULT_MODELS.get(provider, "")

        if token:
            _save_setting("github_token", token)
        if api_key and provider not in _LOCAL_PROVIDERS:
            _save_setting("ai_api_key", api_key)
        _save_setting("ai_provider", provider)
        _save_setting("ai_model", model)

        status_text.value = "Settings saved successfully."
        status_text.color = ft.Colors.GREEN_400
        page.update()

    save_button = ft.ElevatedButton(
        "Save Settings",
        icon=ft.Icons.SAVE,
        on_click=save_settings,
    )

    return ft.Column(
        controls=[
            ft.Text("Settings", size=28, weight=ft.FontWeight.BOLD),
            ft.Divider(),
            ft.Text("GitHub Configuration", size=18, weight=ft.FontWeight.W_500),
            github_token_field,
            github_token_help,
            ft.Container(height=16),
            ft.Text("AI Configuration", size=18, weight=ft.FontWeight.W_500),
            ai_provider_dropdown,
            local_help,
            ollama_help,
            ai_model_field,
            ai_api_key_field,
            ft.Container(height=16),
            ft.Row(controls=[save_button, status_text]),
        ],
        scroll=ft.ScrollMode.AUTO,
        spacing=8,
        expand=True,
    )
