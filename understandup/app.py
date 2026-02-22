"""Flet application shell with NavigationRail.

Views are built once and cached so that in-flight state (e.g. model
downloads, refresh progress) is preserved across tab switches.  Each
view can expose an ``on_activate`` callback that is invoked whenever
the user navigates back to it — used to refresh DB-backed lists.
"""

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

    # Build each view once and cache it — preserves in-flight state
    # (downloads, progress bars, text input) across tab switches.
    views: dict[int, ft.Control] = {
        0: build_dashboard_view(page),
        1: build_developers_view(page),
        2: build_repositories_view(page),
        3: build_settings_view(page),
    }

    # Content area that swaps based on navigation selection
    content_area = ft.Container(expand=True, padding=24)

    def show_view(index: int) -> None:
        """Show the cached view for *index* and fire its on_activate hook."""
        view = views.get(index, views[0])
        content_area.content = view

        # If the view exposes an on_activate hook, call it so DB-backed
        # lists can refresh without destroying the rest of the view state.
        on_activate = getattr(view, "on_activate", None)
        if callable(on_activate):
            on_activate()

    def on_nav_change(e: Any) -> None:
        """Handle navigation rail selection change."""
        selected = e.control.selected_index
        show_view(selected)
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
    show_view(0)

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
