"""Flet application shell with NavigationRail."""

from typing import Any

import flet as ft

from understandup.models import init_db
from understandup.views.dashboard_view import build_dashboard_view
from understandup.views.developers_view import build_developers_view
from understandup.views.repositories_view import build_repositories_view
from understandup.views.settings_view import build_settings_view


def main(page: ft.Page) -> None:
    """Entry point for the Flet application."""
    page.title = "UnderStandup"
    page.window.width = 960
    page.window.height = 680
    page.theme_mode = ft.ThemeMode.DARK

    # Initialize database
    init_db()

    # Content area that swaps based on navigation selection
    content_area = ft.Container(expand=True, padding=24)

    def load_view(index: int) -> ft.Control:
        """Return the view for the given navigation index."""
        if index == 0:
            return build_dashboard_view(page)
        elif index == 1:
            return build_developers_view(page)
        elif index == 2:
            return build_repositories_view(page)
        elif index == 3:
            return build_settings_view(page)
        return build_dashboard_view(page)

    def on_nav_change(e: Any) -> None:
        """Handle navigation rail selection change."""
        selected = e.control.selected_index
        content_area.content = load_view(selected)
        page.update()

    nav_rail = ft.NavigationRail(
        selected_index=0,
        label_type=ft.NavigationRailLabelType.ALL,
        min_width=100,
        min_extended_width=200,
        destinations=[
            ft.NavigationRailDestination(
                icon=ft.Icons.DASHBOARD_OUTLINED,
                selected_icon=ft.Icons.DASHBOARD,
                label="Dashboard",
            ),
            ft.NavigationRailDestination(
                icon=ft.Icons.PEOPLE_OUTLINED,
                selected_icon=ft.Icons.PEOPLE,
                label="Developers",
            ),
            ft.NavigationRailDestination(
                icon=ft.Icons.SOURCE_OUTLINED,
                selected_icon=ft.Icons.SOURCE,
                label="Repositories",
            ),
            ft.NavigationRailDestination(
                icon=ft.Icons.SETTINGS_OUTLINED,
                selected_icon=ft.Icons.SETTINGS,
                label="Settings",
            ),
        ],
        on_change=on_nav_change,
    )

    # Load initial view
    content_area.content = load_view(0)

    page.add(
        ft.Row(
            controls=[
                nav_rail,
                ft.VerticalDivider(width=1),
                content_area,
            ],
            expand=True,
        )
    )


def run_app() -> None:
    """Launch the Flet app."""
    ft.app(target=main)
