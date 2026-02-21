"""Settings view — manage GitHub PAT and AI API keys."""

from typing import Any

import flet as ft

from understandup.crypto import decrypt, encrypt
from understandup.models import Setting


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

    ai_provider_dropdown = ft.Dropdown(
        label="AI Provider",
        width=500,
        value=_get_setting("ai_provider") or "openai",
        options=[
            ft.dropdown.Option("openai", "OpenAI"),
            ft.dropdown.Option("ollama", "Ollama (Local)"),
        ],
    )

    ai_api_key_field = ft.TextField(
        label="AI API Key",
        password=True,
        can_reveal_password=True,
        value=_get_setting("ai_api_key"),
        width=500,
        hint_text="sk-xxxxxxxxxxxxxxxxxxxx",
    )

    status_text = ft.Text("", color=ft.Colors.GREEN_400)

    def save_settings(e: Any) -> None:
        """Save all settings to the database."""
        token = github_token_field.value or ""
        provider = ai_provider_dropdown.value or "openai"
        api_key = ai_api_key_field.value or ""

        if token:
            _save_setting("github_token", token)
        if api_key:
            _save_setting("ai_api_key", api_key)
        _save_setting("ai_provider", provider)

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
            ai_api_key_field,
            ft.Container(height=16),
            ft.Row(controls=[save_button, status_text]),
        ],
        scroll=ft.ScrollMode.AUTO,
        spacing=8,
        expand=True,
    )
