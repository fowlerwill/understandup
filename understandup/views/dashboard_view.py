"""Dashboard view — daily developer activity summaries.

Shows a vertical list of developer activity cards, each displaying the
developer's name, their AI-generated summary, and an expandable list
of clickable PR links.  A Refresh button triggers sync + summarize
with a progress bar and per-step status updates.
"""

from __future__ import annotations

import datetime
import logging
import threading
from typing import Any

import flet as ft

from understandup.models import Developer, PullRequest

logger = logging.getLogger(__name__)

# How far back to look for recent PR activity
_LOOKBACK_HOURS = 24


# ── Data helpers ────────────────────────────────────────────────────


def _get_recent_prs(
    developer: Developer,
    lookback_hours: int = _LOOKBACK_HOURS,
) -> list[PullRequest]:
    """Return PRs for a developer merged within the lookback window."""
    since = datetime.datetime.now(tz=datetime.UTC) - datetime.timedelta(
        hours=lookback_hours,
    )
    return list(
        PullRequest.select()
        .where(
            (PullRequest.developer == developer) & (PullRequest.merged_at >= since),
        )
        .order_by(PullRequest.merged_at.desc())
    )


def _get_developer_cards_data() -> list[dict[str, Any]]:
    """Build card data for every tracked developer with recent activity."""
    developers = Developer.select().order_by(Developer.display_name)
    cards: list[dict[str, Any]] = []

    for dev in developers:
        prs = _get_recent_prs(dev)
        if not prs:
            continue

        # Use the ai_summary from the first PR (all PRs for a dev
        # in the same batch share the same summary text).
        summary = prs[0].ai_summary or ""

        cards.append(
            {
                "developer": dev,
                "summary": summary,
                "prs": prs,
            }
        )

    return cards


# ── UI builders ─────────────────────────────────────────────────────


def _build_pr_link(pr: PullRequest, page: ft.Page) -> ft.Row:
    """Build a single clickable PR link row that opens in the browser."""
    url: str = pr.html_url

    def open_pr(e: Any) -> None:
        page.launch_url(url)

    return ft.Row(
        controls=[
            ft.Icon(ft.Icons.MERGE_TYPE, size=16, color=ft.Colors.PURPLE_300),
            ft.TextButton(
                content=ft.Text(
                    pr.title,
                    size=13,
                    color=ft.Colors.BLUE_300,
                    max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    tooltip=url,
                ),
                on_click=open_pr,
                expand=True,
            ),
        ],
        spacing=6,
    )


def _build_activity_card(data: dict[str, Any], page: ft.Page) -> ft.Card:
    """Build an activity card for a single developer."""
    dev: Developer = data["developer"]
    summary: str = data["summary"]
    prs: list[PullRequest] = data["prs"]

    pr_links_column = ft.Column(
        controls=[_build_pr_link(pr, page) for pr in prs],
        spacing=4,
        visible=False,
    )

    expand_icon_container = ft.Container(
        content=ft.Icon(ft.Icons.EXPAND_MORE, size=20),
    )

    def toggle_prs(e: Any) -> None:
        pr_links_column.visible = not pr_links_column.visible
        expand_icon_container.content = ft.Icon(
            ft.Icons.EXPAND_LESS if pr_links_column.visible else ft.Icons.EXPAND_MORE,
            size=20,
        )
        page.update()

    summary_text = summary if summary else "No summary yet — click Refresh to generate."

    return ft.Card(
        content=ft.Container(
            content=ft.Column(
                controls=[
                    # Header row
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.PERSON, color=ft.Colors.TEAL_400),
                            ft.Text(
                                dev.display_name,
                                size=16,
                                weight=ft.FontWeight.BOLD,
                                expand=True,
                            ),
                            ft.Text(
                                f"{len(prs)} PR{'s' if len(prs) != 1 else ''}",
                                size=13,
                                color=ft.Colors.GREY_500,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.START,
                    ),
                    # Summary
                    ft.Text(
                        summary_text,
                        size=14,
                        color=(ft.Colors.WHITE_70 if summary else ft.Colors.GREY_500),
                        italic=not bool(summary),
                    ),
                    # Expandable PR links
                    ft.Container(
                        content=ft.Column(
                            controls=[
                                ft.Row(
                                    controls=[
                                        ft.TextButton(
                                            content=ft.Row(
                                                controls=[
                                                    ft.Text(
                                                        "Pull Requests",
                                                        size=12,
                                                        color=ft.Colors.GREY_400,
                                                    ),
                                                    expand_icon_container,
                                                ],
                                                spacing=4,
                                            ),
                                            on_click=toggle_prs,
                                        ),
                                    ],
                                ),
                                pr_links_column,
                            ],
                            spacing=4,
                        ),
                    ),
                ],
                spacing=8,
            ),
            padding=16,
        ),
        elevation=2,
    )


def _build_empty_state() -> ft.Container:
    """Build the empty state shown when there's no recent activity."""
    return ft.Container(
        content=ft.Column(
            controls=[
                ft.Icon(
                    ft.Icons.DASHBOARD_OUTLINED,
                    size=64,
                    color=ft.Colors.GREY_400,
                ),
                ft.Text(
                    "No recent activity",
                    size=20,
                    color=ft.Colors.GREY_500,
                ),
                ft.Text(
                    "Add repositories and developers, then click Refresh "
                    "to sync PRs and generate summaries.",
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
    )


# ── Main view builder ──────────────────────────────────────────────


def build_dashboard_view(page: ft.Page) -> ft.Column:
    """Build the dashboard view with developer activity cards."""
    cards_column = ft.Column(spacing=12, expand=True, scroll=ft.ScrollMode.AUTO)
    status_text = ft.Text("", size=12)
    progress_bar = ft.ProgressBar(visible=False)

    refresh_button = ft.Button(
        "Refresh",
        icon=ft.Icons.REFRESH,
    )

    def load_cards() -> None:
        """Load developer activity cards from the database."""
        cards_column.controls.clear()
        cards_data = _get_developer_cards_data()

        if not cards_data:
            cards_column.controls.append(_build_empty_state())
        else:
            for data in cards_data:
                cards_column.controls.append(_build_activity_card(data, page))

        page.update()

    def _set_status(text: str, color: str) -> None:
        """Update the status text and trigger a page update."""
        status_text.value = text
        status_text.color = color
        page.update()

    def on_refresh(e: Any) -> None:
        """Sync PRs from GitHub and generate AI summaries."""
        # Avoid circular imports — import here on user action
        from understandup.summarizer import summarize_all
        from understandup.sync import sync_all

        # Disable button and show progress bar
        refresh_button.disabled = True
        progress_bar.visible = True
        _set_status("Syncing PRs from GitHub...", ft.Colors.BLUE_400)

        def do_refresh() -> None:
            try:
                # Phase 1: Sync
                sync_results = sync_all(lookback_hours=_LOOKBACK_HOURS)
                total_created = sum(r.prs_created for r in sync_results)
                total_repos = len(sync_results)
                sync_errors = sum(len(r.errors) for r in sync_results)

                _set_status(
                    f"Synced {total_repos} repo{'s' if total_repos != 1 else ''} "
                    f"— found {total_created} new PR{'s' if total_created != 1 else ''}. "
                    "Generating summaries...",
                    ft.Colors.BLUE_400,
                )

                # Phase 2: Summarize with per-developer progress
                def on_summarize_progress(msg: str) -> None:
                    _set_status(msg, ft.Colors.BLUE_400)

                summarize_result = summarize_all(
                    lookback_hours=_LOOKBACK_HOURS,
                    on_progress=on_summarize_progress,
                )

                # Phase 3: Done
                parts: list[str] = []
                parts.append(
                    f"Synced {total_created} new PR{'s' if total_created != 1 else ''} "
                    f"from {total_repos} repo{'s' if total_repos != 1 else ''}"
                )
                if summarize_result.total_summarized > 0:
                    n_devs = len(summarize_result.summaries)
                    parts.append(
                        f"summarized {summarize_result.total_summarized} "
                        f"PR{'s' if summarize_result.total_summarized != 1 else ''} "
                        f"for {n_devs} developer{'s' if n_devs != 1 else ''}"
                    )
                error_count = sync_errors + summarize_result.total_errors
                if error_count > 0:
                    parts.append(f"{error_count} error{'s' if error_count != 1 else ''}")
                final_color = ft.Colors.GREEN_400 if error_count == 0 else ft.Colors.ORANGE_400
                status_text.value = " · ".join(parts) + "."
                status_text.color = final_color
            except ValueError as exc:
                # Missing GitHub token, etc.
                status_text.value = str(exc)
                status_text.color = ft.Colors.RED_400
            except Exception as exc:
                status_text.value = f"Refresh failed: {exc}"
                status_text.color = ft.Colors.RED_400
                logger.exception("Dashboard refresh failed")
            finally:
                progress_bar.visible = False
                refresh_button.disabled = False

            load_cards()

        # Run sync+summarize in a background thread so the UI doesn't freeze
        threading.Thread(target=do_refresh, daemon=True).start()

    refresh_button.on_click = on_refresh

    # Initial load
    load_cards()

    # Attach on_activate hook so app.py can refresh cards on tab switch
    view = ft.Column(
        controls=[
            ft.Row(
                controls=[
                    ft.Text("Dashboard", size=28, weight=ft.FontWeight.BOLD),
                    ft.Container(expand=True),
                    refresh_button,
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            status_text,
            progress_bar,
            ft.Divider(),
            cards_column,
        ],
        expand=True,
        spacing=8,
    )
    view.on_activate = load_cards  # type: ignore[attr-defined]
    return view
