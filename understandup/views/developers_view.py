"""Developers CRUD view — add and remove tracked developers."""

from typing import Any

import flet as ft

from understandup.models import Developer


def build_developers_view(page: ft.Page) -> ft.Column:
    """Build the developers management view."""
    name_input = ft.TextField(
        label="Display Name",
        hint_text="e.g. Jane Smith",
        width=250,
    )
    username_input = ft.TextField(
        label="GitHub Username",
        hint_text="e.g. janesmith",
        width=250,
    )
    status_text = ft.Text("", size=12)
    dev_list = ft.Column(spacing=4)

    def refresh_list() -> None:
        """Reload the developer list from the database."""
        dev_list.controls.clear()
        devs = Developer.select().order_by(Developer.display_name)
        if not devs:
            dev_list.controls.append(
                ft.Text("No developers tracked yet.", color=ft.Colors.GREY_500, italic=True)
            )
        for dev in devs:
            dev_list.controls.append(_build_dev_row(dev, on_delete=delete_dev))
        page.update()

    def add_dev(e: Any) -> None:
        """Add a new developer."""
        display = (name_input.value or "").strip()
        username = (username_input.value or "").strip()

        if not display or not username:
            status_text.value = "Both fields are required."
            status_text.color = ft.Colors.RED_400
            page.update()
            return
        try:
            Developer.create(display_name=display, github_username=username)
            name_input.value = ""
            username_input.value = ""
            status_text.value = f"Added '{display}' (@{username})."
            status_text.color = ft.Colors.GREEN_400
        except Exception:
            status_text.value = f"GitHub username '@{username}' is already tracked."
            status_text.color = ft.Colors.ORANGE_400
        refresh_list()

    def delete_dev(dev_id: int) -> None:
        """Delete a developer by ID."""
        Developer.delete_by_id(dev_id)
        status_text.value = "Developer removed."
        status_text.color = ft.Colors.GREY_500
        refresh_list()

    add_button = ft.ElevatedButton("Add Developer", icon=ft.Icons.PERSON_ADD, on_click=add_dev)

    # Initial load
    refresh_list()

    view = ft.Column(
        controls=[
            ft.Text("Developers", size=28, weight=ft.FontWeight.BOLD),
            ft.Divider(),
            ft.Row(controls=[name_input, username_input, add_button]),
            status_text,
            ft.Container(height=8),
            ft.Text("Tracked Developers", size=16, weight=ft.FontWeight.W_500),
            dev_list,
        ],
        scroll=ft.ScrollMode.AUTO,
        spacing=8,
        expand=True,
    )
    view.on_activate = refresh_list  # type: ignore[attr-defined]
    return view


def _build_dev_row(
    dev: Developer,
    on_delete: Any,
) -> ft.Row:
    """Build a single row for a developer."""
    return ft.Row(
        controls=[
            ft.Icon(ft.Icons.PERSON_OUTLINED, color=ft.Colors.TEAL_400),
            ft.Text(dev.display_name, size=14, weight=ft.FontWeight.W_500),
            ft.Text(f"@{dev.github_username}", size=14, color=ft.Colors.GREY_500, expand=True),
            ft.IconButton(
                icon=ft.Icons.DELETE_OUTLINE,
                icon_color=ft.Colors.RED_400,
                tooltip="Remove developer",
                on_click=lambda e, did=dev.id: on_delete(did),
            ),
        ],
    )
