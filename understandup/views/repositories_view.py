"""Repositories CRUD view — add and remove tracked GitHub repositories."""

from typing import Any

import flet as ft

from understandup.models import Repository


def build_repositories_view(page: ft.Page) -> ft.Column:
    """Build the repositories management view."""
    repo_input = ft.TextField(
        label="Repository (org/repo)",
        hint_text="e.g. facebook/react",
        width=400,
    )
    status_text = ft.Text("", size=12)
    repo_list = ft.Column(spacing=4)

    def refresh_list() -> None:
        """Reload the repository list from the database."""
        repo_list.controls.clear()
        repos = Repository.select().order_by(Repository.full_name)
        if not repos:
            repo_list.controls.append(
                ft.Text("No repositories tracked yet.", color=ft.Colors.GREY_500, italic=True)
            )
        for repo in repos:
            repo_list.controls.append(_build_repo_row(repo, on_delete=delete_repo))
        page.update()

    def add_repo(e: Any) -> None:
        """Add a new repository."""
        name = (repo_input.value or "").strip()
        if not name:
            status_text.value = "Please enter a repository name."
            status_text.color = ft.Colors.RED_400
            page.update()
            return
        if "/" not in name or len(name.split("/")) != 2:
            status_text.value = "Format must be 'org/repo' (e.g. facebook/react)."
            status_text.color = ft.Colors.RED_400
            page.update()
            return
        try:
            Repository.create(full_name=name)
            repo_input.value = ""
            status_text.value = f"Added '{name}'."
            status_text.color = ft.Colors.GREEN_400
        except Exception:
            status_text.value = f"'{name}' is already tracked."
            status_text.color = ft.Colors.ORANGE_400
        refresh_list()

    def delete_repo(repo_id: int) -> None:
        """Delete a repository by ID."""
        Repository.delete_by_id(repo_id)
        status_text.value = "Repository removed."
        status_text.color = ft.Colors.GREY_500
        refresh_list()

    add_button = ft.ElevatedButton("Add Repository", icon=ft.Icons.ADD, on_click=add_repo)

    # Initial load
    refresh_list()

    view = ft.Column(
        controls=[
            ft.Text("Repositories", size=28, weight=ft.FontWeight.BOLD),
            ft.Divider(),
            ft.Row(controls=[repo_input, add_button]),
            status_text,
            ft.Container(height=8),
            ft.Text("Tracked Repositories", size=16, weight=ft.FontWeight.W_500),
            repo_list,
        ],
        scroll=ft.ScrollMode.AUTO,
        spacing=8,
        expand=True,
    )
    view.on_activate = refresh_list  # type: ignore[attr-defined]
    return view


def _build_repo_row(
    repo: Repository,
    on_delete: Any,
) -> ft.Row:
    """Build a single row for a repository."""
    return ft.Row(
        controls=[
            ft.Icon(ft.Icons.FOLDER_OUTLINED, color=ft.Colors.BLUE_400),
            ft.Text(repo.full_name, size=14, expand=True),
            ft.Text(
                f"Last synced: {repo.last_synced_at or 'Never'}",
                size=12,
                color=ft.Colors.GREY_500,
            ),
            ft.IconButton(
                icon=ft.Icons.DELETE_OUTLINE,
                icon_color=ft.Colors.RED_400,
                tooltip="Remove repository",
                on_click=lambda e, rid=repo.id: on_delete(rid),
            ),
        ],
    )
