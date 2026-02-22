"""Tests for the dashboard view."""

from __future__ import annotations

import datetime
from unittest.mock import MagicMock

import flet as ft

from understandup.models import Developer, PullRequest, Repository
from understandup.views.dashboard_view import (
    _build_activity_card,
    _build_empty_state,
    _build_pr_link,
    _get_developer_cards_data,
    _get_recent_prs,
    build_dashboard_view,
)

NOW = datetime.datetime.now(tz=datetime.UTC)
RECENT = NOW - datetime.timedelta(hours=2)
OLD = NOW - datetime.timedelta(hours=48)


def _create_fixtures(
    *,
    pr_merged_at: datetime.datetime = RECENT,
    ai_summary: str | None = None,
    count: int = 1,
) -> tuple[Repository, Developer, list[PullRequest]]:
    """Create a repo, developer, and PRs for testing."""
    repo = Repository.create(full_name="org/repo")
    dev = Developer.create(display_name="Alice", github_username="alice")
    prs: list[PullRequest] = []
    for i in range(count):
        pr = PullRequest.create(
            repo=repo,
            developer=dev,
            github_id=1000 + i,
            title=f"Fix bug #{i + 1}",
            body=f"Fixes issue {i + 1}",
            merged_at=pr_merged_at,
            html_url=f"https://github.com/org/repo/pull/{i + 1}",
            ai_summary=ai_summary,
        )
        prs.append(pr)
    return repo, dev, prs


# ── Data helpers ────────────────────────────────────────────────────


class TestGetRecentPrs:
    """Tests for _get_recent_prs helper."""

    def test_returns_recent_prs(self) -> None:
        _repo, dev, prs = _create_fixtures()
        result = _get_recent_prs(dev)
        assert len(result) == 1
        assert result[0].github_id == prs[0].github_id

    def test_excludes_old_prs(self) -> None:
        _repo, dev, _prs = _create_fixtures(pr_merged_at=OLD)
        result = _get_recent_prs(dev)
        assert len(result) == 0

    def test_returns_multiple_prs(self) -> None:
        _repo, dev, _prs = _create_fixtures(count=3)
        result = _get_recent_prs(dev)
        assert len(result) == 3

    def test_returns_prs_for_correct_developer(self) -> None:
        repo = Repository.create(full_name="org/repo")
        alice = Developer.create(display_name="Alice", github_username="alice")
        bob = Developer.create(display_name="Bob", github_username="bob")

        PullRequest.create(
            repo=repo,
            developer=alice,
            github_id=1000,
            title="Alice PR",
            merged_at=RECENT,
            html_url="https://github.com/org/repo/pull/1",
        )
        PullRequest.create(
            repo=repo,
            developer=bob,
            github_id=1001,
            title="Bob PR",
            merged_at=RECENT,
            html_url="https://github.com/org/repo/pull/2",
        )

        alice_prs = _get_recent_prs(alice)
        assert len(alice_prs) == 1
        assert alice_prs[0].title == "Alice PR"

    def test_ordered_by_merged_at_desc(self) -> None:
        repo = Repository.create(full_name="org/repo")
        dev = Developer.create(display_name="Alice", github_username="alice")

        PullRequest.create(
            repo=repo,
            developer=dev,
            github_id=1000,
            title="Earlier PR",
            merged_at=NOW - datetime.timedelta(hours=3),
            html_url="https://github.com/org/repo/pull/1",
        )
        PullRequest.create(
            repo=repo,
            developer=dev,
            github_id=1001,
            title="Later PR",
            merged_at=NOW - datetime.timedelta(hours=1),
            html_url="https://github.com/org/repo/pull/2",
        )

        result = _get_recent_prs(dev)
        assert result[0].title == "Later PR"
        assert result[1].title == "Earlier PR"


class TestGetDeveloperCardsData:
    """Tests for _get_developer_cards_data helper."""

    def test_returns_cards_for_active_developers(self) -> None:
        _repo, dev, _prs = _create_fixtures(ai_summary="Great work.")
        cards = _get_developer_cards_data()
        assert len(cards) == 1
        assert cards[0]["developer"].github_username == "alice"
        assert cards[0]["summary"] == "Great work."
        assert len(cards[0]["prs"]) == 1

    def test_excludes_developers_with_no_recent_prs(self) -> None:
        _repo, _dev, _prs = _create_fixtures(pr_merged_at=OLD)
        cards = _get_developer_cards_data()
        assert len(cards) == 0

    def test_empty_summary_when_no_ai_summary(self) -> None:
        _repo, _dev, _prs = _create_fixtures(ai_summary=None)
        cards = _get_developer_cards_data()
        assert cards[0]["summary"] == ""

    def test_multiple_developers(self) -> None:
        repo = Repository.create(full_name="org/repo")
        alice = Developer.create(display_name="Alice", github_username="alice")
        bob = Developer.create(display_name="Bob", github_username="bob")

        for dev, gid in [(alice, 1000), (bob, 1001)]:
            PullRequest.create(
                repo=repo,
                developer=dev,
                github_id=gid,
                title=f"PR by {dev.display_name}",
                merged_at=RECENT,
                html_url=f"https://github.com/org/repo/pull/{gid}",
                ai_summary=f"Summary for {dev.display_name}.",
            )

        cards = _get_developer_cards_data()
        assert len(cards) == 2
        names = {c["developer"].display_name for c in cards}
        assert names == {"Alice", "Bob"}

    def test_no_developers(self) -> None:
        cards = _get_developer_cards_data()
        assert cards == []


# ── PR link builder ─────────────────────────────────────────────────


class TestBuildPrLink:
    """Tests for _build_pr_link UI builder."""

    def test_returns_row_with_clickable_link(self) -> None:
        _repo, _dev, prs = _create_fixtures()
        page = MagicMock(spec=ft.Page)
        row = _build_pr_link(prs[0], page)
        assert isinstance(row, ft.Row)
        assert len(row.controls) == 2
        # Second control should be a TextButton (clickable)
        btn = row.controls[1]
        assert isinstance(btn, ft.TextButton)

    def test_link_text_contains_pr_title(self) -> None:
        _repo, _dev, prs = _create_fixtures()
        page = MagicMock(spec=ft.Page)
        row = _build_pr_link(prs[0], page)
        btn = row.controls[1]
        assert isinstance(btn, ft.TextButton)
        text = btn.content
        assert isinstance(text, ft.Text)
        assert "Fix bug #1" in (text.value or "")

    def test_link_tooltip_is_github_url(self) -> None:
        _repo, _dev, prs = _create_fixtures()
        page = MagicMock(spec=ft.Page)
        row = _build_pr_link(prs[0], page)
        btn = row.controls[1]
        assert isinstance(btn, ft.TextButton)
        text = btn.content
        assert isinstance(text, ft.Text)
        assert text.tooltip == "https://github.com/org/repo/pull/1"

    def test_clicking_link_launches_url(self) -> None:
        _repo, _dev, prs = _create_fixtures()
        page = MagicMock(spec=ft.Page)
        row = _build_pr_link(prs[0], page)
        btn = row.controls[1]
        assert isinstance(btn, ft.TextButton)
        # Simulate click
        btn.on_click(MagicMock())
        page.launch_url.assert_called_once_with("https://github.com/org/repo/pull/1")


# ── Activity card builder ──────────────────────────────────────────


class TestBuildActivityCard:
    """Tests for _build_activity_card UI builder."""

    def test_returns_card(self) -> None:
        _repo, dev, prs = _create_fixtures(ai_summary="Ship it.", count=2)
        page = MagicMock(spec=ft.Page)
        data = {"developer": dev, "summary": "Ship it.", "prs": prs}
        card = _build_activity_card(data, page)
        assert isinstance(card, ft.Card)

    def test_shows_pr_count(self) -> None:
        _repo, dev, prs = _create_fixtures(ai_summary="Done.", count=3)
        page = MagicMock(spec=ft.Page)
        data = {"developer": dev, "summary": "Done.", "prs": prs}
        card = _build_activity_card(data, page)
        container = card.content
        assert isinstance(container, ft.Container)
        col = container.content
        assert isinstance(col, ft.Column)
        header_row = col.controls[0]
        assert isinstance(header_row, ft.Row)
        count_text = header_row.controls[2]
        assert isinstance(count_text, ft.Text)
        assert "3 PRs" in (count_text.value or "")


# ── Empty state ─────────────────────────────────────────────────────


class TestBuildEmptyState:
    """Tests for _build_empty_state UI builder."""

    def test_returns_container(self) -> None:
        result = _build_empty_state()
        assert isinstance(result, ft.Container)

    def test_contains_no_activity_text(self) -> None:
        result = _build_empty_state()
        col = result.content
        assert isinstance(col, ft.Column)
        texts = [c for c in col.controls if isinstance(c, ft.Text)]
        text_values = [t.value for t in texts]
        assert any("No recent activity" in (v or "") for v in text_values)


# ── Main view builder ──────────────────────────────────────────────


class TestBuildDashboardView:
    """Tests for the main build_dashboard_view function."""

    def test_returns_column(self) -> None:
        page = MagicMock(spec=ft.Page)
        view = build_dashboard_view(page)
        assert isinstance(view, ft.Column)

    def test_has_refresh_button(self) -> None:
        page = MagicMock(spec=ft.Page)
        view = build_dashboard_view(page)
        header_row = view.controls[0]
        assert isinstance(header_row, ft.Row)
        refresh_btn = header_row.controls[-1]
        assert isinstance(refresh_btn, ft.Button)

    def test_has_progress_bar(self) -> None:
        page = MagicMock(spec=ft.Page)
        view = build_dashboard_view(page)
        # Layout: [header_row, status_text, progress_bar, divider, cards_column]
        progress = view.controls[2]
        assert isinstance(progress, ft.ProgressBar)
        assert progress.visible is False

    def test_shows_empty_state_when_no_data(self) -> None:
        page = MagicMock(spec=ft.Page)
        view = build_dashboard_view(page)
        # Cards column is at index 4 now (header, status, progress, divider, cards)
        cards_col = view.controls[4]
        assert isinstance(cards_col, ft.Column)
        assert len(cards_col.controls) == 1
        assert isinstance(cards_col.controls[0], ft.Container)

    def test_shows_cards_when_data_exists(self) -> None:
        _create_fixtures(ai_summary="Great progress.", count=2)
        page = MagicMock(spec=ft.Page)
        view = build_dashboard_view(page)
        cards_col = view.controls[4]
        assert isinstance(cards_col, ft.Column)
        assert len(cards_col.controls) == 1
        assert isinstance(cards_col.controls[0], ft.Card)

    def test_has_on_activate_hook(self) -> None:
        page = MagicMock(spec=ft.Page)
        view = build_dashboard_view(page)
        assert hasattr(view, "on_activate")
        assert callable(view.on_activate)  # type: ignore[attr-defined]


# ── Refresh integration ─────────────────────────────────────────────


class TestRefreshIntegration:
    """Tests for the refresh button's sync + summarize integration."""

    def test_lookback_hours_constant(self) -> None:
        from understandup.views.dashboard_view import _LOOKBACK_HOURS

        assert _LOOKBACK_HOURS == 24
