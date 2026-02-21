"""Settings view — manage GitHub PAT and AI configuration."""

from typing import Any

import flet as ft

from understandup.crypto import decrypt, encrypt
from understandup.models import Setting

# Providers that run locally and don't need an API key
_LOCAL_PROVIDERS = {"ollama"}

_DEFAULT_MODELS: dict[str, str] = {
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

    saved_provider = _get_setting("ai_provider") or "ollama"
    saved_model = _get_setting("ai_model") or _DEFAULT_MODELS.get(saved_provider, "")

    ai_model_field = ft.TextField(
        label="Model Name",
        value=saved_model,
        width=500,
        hint_text=_DEFAULT_MODELS.get(saved_provider, "model-name"),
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

    ollama_help = ft.Container(
        content=ft.Column(
            controls=[
                ft.Text(
                    "Ollama runs AI models locally — no API key or cloud account needed.",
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
        visible=saved_provider in _LOCAL_PROVIDERS,
        padding=ft.padding.only(left=8),
    )

    status_text = ft.Text("", color=ft.Colors.GREEN_400)

    def on_provider_change(e: Any) -> None:
        """Toggle API key visibility and update defaults based on provider."""
        provider = ai_provider_dropdown.value or "ollama"
        is_local = provider in _LOCAL_PROVIDERS
        ai_api_key_field.visible = not is_local
        ollama_help.visible = is_local

        # Update model hint and default if user hasn't customized it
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
            ft.dropdown.Option("ollama", "Ollama (Local — no API key needed)"),
            ft.dropdown.Option("openai", "OpenAI"),
        ],
        on_select=on_provider_change,
    )

    def save_settings(e: Any) -> None:
        """Save all settings to the database."""
        token = github_token_field.value or ""
        provider = ai_provider_dropdown.value or "ollama"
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
            ft.Container(height=16),
            ft.Text("AI Configuration", size=18, weight=ft.FontWeight.W_500),
            ai_provider_dropdown,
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
