"""Dashboard view — placeholder for Phase 2."""

import flet as ft


def build_dashboard_view(page: ft.Page) -> ft.Column:
    """Build the dashboard view (placeholder until Phase 2)."""
    return ft.Column(
        controls=[
            ft.Text("Dashboard", size=28, weight=ft.FontWeight.BOLD),
            ft.Divider(),
            ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Icon(ft.Icons.DASHBOARD_OUTLINED, size=64, color=ft.Colors.GREY_400),
                        ft.Text(
                            "Coming in Phase 2",
                            size=20,
                            color=ft.Colors.GREY_500,
                        ),
                        ft.Text(
                            "The dashboard will show daily developer activity summaries "
                            "generated from merged pull requests.",
                            size=14,
                            color=ft.Colors.GREY_400,
                            text_align=ft.TextAlign.CENTER,
                            width=400,
                        ),
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                ),
                alignment=ft.Alignment(0, 0),
                expand=True,
            ),
        ],
        expand=True,
        spacing=16,
    )
