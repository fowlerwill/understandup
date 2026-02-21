"""Tests for the GitHub PR sync service."""

from __future__ import annotations

import datetime
from unittest.mock import MagicMock, patch

import pytest

from understandup.crypto import encrypt
from understandup.models import Developer, PullRequest, Repository, Setting
from understandup.sync import (
    SyncResult,
    _cutoff_time,
    _get_github_client,
    _get_tracked_usernames,
    _to_utc,
    sync_all,
    sync_repo,
)

UTC = datetime.UTC
NOW = datetime.datetime(2026, 2, 21, 12, 0, 0, tzinfo=UTC)
ONE_HOUR_AGO = NOW - datetime.timedelta(hours=1)
TWO_DAYS_AGO = NOW - datetime.timedelta(days=2)


def _make_mock_pr(
    *,
    pr_id: int = 100,
    number: int = 1,
    title: str = "Fix bug",
    body: str = "Fixes a bug",
    merged_at: datetime.datetime | None = ONE_HOUR_AGO,
    updated_at: datetime.datetime = NOW,
    html_url: str = "https://github.com/org/repo/pull/1",
    user_login: str = "alice",
) -> MagicMock:
    """Create a mock PyGithub PullRequest object."""
    pr = MagicMock()
    pr.id = pr_id
    pr.number = number
    pr.title = title
    pr.body = body
    pr.merged_at = merged_at
    pr.updated_at = updated_at
    pr.html_url = html_url
    pr.user.login = user_login
    return pr


class TestGetGithubClient:
    """Tests for _get_github_client."""

    def test_raises_when_no_token(self) -> None:
        """Should raise ValueError when no GitHub token is configured."""
        with pytest.raises(ValueError, match="GitHub token not configured"):
            _get_github_client()

    def test_raises_when_empty_token(self) -> None:
        """Should raise ValueError when token is empty string."""
        Setting.create(key="github_token", value=encrypt(""))
        with pytest.raises(ValueError, match="GitHub token not configured"):
            _get_github_client()

    def test_returns_client_with_token(self) -> None:
        """Should return a Github client when token is configured."""
        Setting.create(key="github_token", value=encrypt("ghp_test123"))
        client = _get_github_client()
        assert client is not None


class TestGetTrackedUsernames:
    """Tests for _get_tracked_usernames."""

    def test_empty_when_no_developers(self) -> None:
        assert _get_tracked_usernames() == set()

    def test_returns_all_usernames(self) -> None:
        Developer.create(display_name="Alice", github_username="alice")
        Developer.create(display_name="Bob", github_username="bob")
        assert _get_tracked_usernames() == {"alice", "bob"}


class TestCutoffTime:
    """Tests for _cutoff_time."""

    def test_uses_last_synced_when_available(self) -> None:
        last_synced = datetime.datetime(2026, 2, 20, 10, 0, 0, tzinfo=UTC)
        assert _cutoff_time(last_synced) == last_synced

    def test_falls_back_to_lookback_hours(self) -> None:
        with patch("understandup.sync.datetime") as mock_dt:
            mock_dt.datetime.now.return_value = NOW
            mock_dt.timedelta = datetime.timedelta
            mock_dt.timezone = datetime.timezone
            result = _cutoff_time(None, lookback_hours=24)
            expected = NOW - datetime.timedelta(hours=24)
            assert result == expected


class TestToUtc:
    """Tests for _to_utc."""

    def test_naive_datetime_gets_utc(self) -> None:
        naive = datetime.datetime(2026, 2, 21, 12, 0, 0)
        result = _to_utc(naive)
        assert result.tzinfo == UTC

    def test_aware_datetime_preserved(self) -> None:
        aware = datetime.datetime(2026, 2, 21, 12, 0, 0, tzinfo=UTC)
        result = _to_utc(aware)
        assert result == aware


class TestSyncRepo:
    """Tests for sync_repo."""

    def _setup_fixtures(self) -> tuple[Repository, Developer]:
        repo = Repository.create(full_name="org/repo")
        dev = Developer.create(display_name="Alice", github_username="alice")
        return repo, dev

    def test_creates_pr_for_tracked_developer(self) -> None:
        """Should insert a PR when the author is a tracked developer."""
        repo, dev = self._setup_fixtures()

        mock_pr = _make_mock_pr(pr_id=42, user_login="alice")
        mock_gh_repo = MagicMock()
        mock_gh_repo.get_pulls.return_value = [mock_pr]

        mock_client = MagicMock()
        mock_client.get_repo.return_value = mock_gh_repo

        result = sync_repo(repo, mock_client, {"alice"})

        assert result.prs_fetched == 1
        assert result.prs_created == 1
        assert result.prs_skipped == 0
        assert PullRequest.select().count() == 1

        saved_pr = PullRequest.get()
        assert saved_pr.github_id == 42
        assert saved_pr.title == "Fix bug"
        assert saved_pr.developer.github_username == "alice"

    def test_skips_untracked_developer(self) -> None:
        """Should skip PRs from developers not in the tracked set."""
        repo, _dev = self._setup_fixtures()

        mock_pr = _make_mock_pr(user_login="charlie")
        mock_gh_repo = MagicMock()
        mock_gh_repo.get_pulls.return_value = [mock_pr]

        mock_client = MagicMock()
        mock_client.get_repo.return_value = mock_gh_repo

        result = sync_repo(repo, mock_client, {"alice"})

        assert result.prs_fetched == 1
        assert result.prs_created == 0
        assert result.prs_skipped == 1
        assert PullRequest.select().count() == 0

    def test_skips_unmerged_pr(self) -> None:
        """Should skip PRs that were closed but not merged."""
        repo, _dev = self._setup_fixtures()

        mock_pr = _make_mock_pr(merged_at=None, user_login="alice")
        mock_gh_repo = MagicMock()
        mock_gh_repo.get_pulls.return_value = [mock_pr]

        mock_client = MagicMock()
        mock_client.get_repo.return_value = mock_gh_repo

        result = sync_repo(repo, mock_client, {"alice"})

        assert result.prs_fetched == 0
        assert result.prs_created == 0
        assert PullRequest.select().count() == 0

    def test_skips_duplicate_github_id(self) -> None:
        """Should skip PRs that already exist in the database."""
        repo, dev = self._setup_fixtures()

        # Pre-create the PR in the DB
        PullRequest.create(
            repo=repo,
            developer=dev,
            github_id=42,
            title="Existing PR",
            body="Already in DB",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/1",
        )

        mock_pr = _make_mock_pr(pr_id=42, user_login="alice")
        mock_gh_repo = MagicMock()
        mock_gh_repo.get_pulls.return_value = [mock_pr]

        mock_client = MagicMock()
        mock_client.get_repo.return_value = mock_gh_repo

        result = sync_repo(repo, mock_client, {"alice"})

        assert result.prs_fetched == 1
        assert result.prs_created == 0
        assert result.prs_skipped == 1
        # Still only the original PR
        assert PullRequest.select().count() == 1

    def test_early_exit_on_old_updated_at(self) -> None:
        """Should stop iterating when updated_at is older than cutoff."""
        repo, _dev = self._setup_fixtures()

        old_pr = _make_mock_pr(
            updated_at=TWO_DAYS_AGO,
            merged_at=TWO_DAYS_AGO,
            user_login="alice",
        )
        mock_gh_repo = MagicMock()
        mock_gh_repo.get_pulls.return_value = [old_pr]

        mock_client = MagicMock()
        mock_client.get_repo.return_value = mock_gh_repo

        result = sync_repo(repo, mock_client, {"alice"})

        # The PR should be skipped entirely due to early exit
        assert result.prs_fetched == 0
        assert result.prs_created == 0

    def test_updates_last_synced_at(self) -> None:
        """Should update Repository.last_synced_at after sync."""
        repo, _dev = self._setup_fixtures()
        assert repo.last_synced_at is None

        mock_gh_repo = MagicMock()
        mock_gh_repo.get_pulls.return_value = []

        mock_client = MagicMock()
        mock_client.get_repo.return_value = mock_gh_repo

        sync_repo(repo, mock_client, {"alice"})

        repo_refreshed = Repository.get_by_id(repo.get_id())
        assert repo_refreshed.last_synced_at is not None

    def test_handles_repo_access_error(self) -> None:
        """Should capture errors when repo is inaccessible."""
        repo, _dev = self._setup_fixtures()

        mock_client = MagicMock()
        mock_client.get_repo.side_effect = Exception("Not Found")

        result = sync_repo(repo, mock_client, {"alice"})

        assert len(result.errors) == 1
        assert "Not Found" in result.errors[0]

    def test_multiple_prs_mixed(self) -> None:
        """Should handle a mix of tracked/untracked and merged/unmerged PRs."""
        repo, _dev = self._setup_fixtures()
        Developer.create(display_name="Bob", github_username="bob")

        prs = [
            _make_mock_pr(pr_id=1, user_login="alice", title="Alice PR 1"),
            _make_mock_pr(pr_id=2, user_login="bob", title="Bob PR 1"),
            _make_mock_pr(pr_id=3, user_login="charlie", title="Charlie PR"),
            _make_mock_pr(pr_id=4, user_login="alice", merged_at=None, title="Unmerged"),
        ]

        mock_gh_repo = MagicMock()
        mock_gh_repo.get_pulls.return_value = prs

        mock_client = MagicMock()
        mock_client.get_repo.return_value = mock_gh_repo

        result = sync_repo(repo, mock_client, {"alice", "bob"})

        assert result.prs_fetched == 3  # 3 merged (charlie's counts as fetched)
        assert result.prs_created == 2  # alice + bob
        assert result.prs_skipped == 1  # charlie (not tracked)
        assert PullRequest.select().count() == 2

    def test_pr_merged_before_cutoff_skipped(self) -> None:
        """PRs merged before cutoff but updated after should be skipped."""
        repo, _dev = self._setup_fixtures()
        # Set last_synced_at to 1 hour ago
        repo.last_synced_at = ONE_HOUR_AGO
        repo.save()

        mock_pr = _make_mock_pr(
            merged_at=TWO_DAYS_AGO,  # Merged 2 days ago
            updated_at=NOW,  # Updated recently (e.g. comment added)
            user_login="alice",
        )
        mock_gh_repo = MagicMock()
        mock_gh_repo.get_pulls.return_value = [mock_pr]

        mock_client = MagicMock()
        mock_client.get_repo.return_value = mock_gh_repo

        result = sync_repo(repo, mock_client, {"alice"})

        assert result.prs_fetched == 0  # merged_at is before cutoff
        assert result.prs_created == 0


class TestSyncAll:
    """Tests for sync_all."""

    def test_no_repos_returns_empty(self) -> None:
        result = sync_all()
        assert result == []

    def test_no_developers_returns_empty(self) -> None:
        Repository.create(full_name="org/repo")
        result = sync_all()
        assert result == []

    @patch("understandup.sync._get_github_client")
    def test_syncs_all_repos(self, mock_get_client: MagicMock) -> None:
        """Should sync each tracked repository."""
        Setting.create(key="github_token", value=encrypt("ghp_test"))
        Repository.create(full_name="org/repo1")
        Repository.create(full_name="org/repo2")
        Developer.create(display_name="Alice", github_username="alice")

        mock_client = MagicMock()
        mock_get_client.return_value = mock_client

        # Each repo returns an empty PR list
        mock_gh_repo = MagicMock()
        mock_gh_repo.get_pulls.return_value = []
        mock_client.get_repo.return_value = mock_gh_repo

        results = sync_all()

        assert len(results) == 2
        assert results[0].repo_full_name == "org/repo1"
        assert results[1].repo_full_name == "org/repo2"

    @patch("understandup.sync._get_github_client")
    def test_raises_when_no_token(self, mock_get_client: MagicMock) -> None:
        """Should propagate ValueError when no token is configured."""
        Repository.create(full_name="org/repo")
        Developer.create(display_name="Alice", github_username="alice")
        mock_get_client.side_effect = ValueError("GitHub token not configured")

        with pytest.raises(ValueError, match="GitHub token not configured"):
            sync_all()


class TestSyncResult:
    """Tests for the SyncResult dataclass."""

    def test_default_values(self) -> None:
        result = SyncResult(repo_full_name="org/repo")
        assert result.prs_fetched == 0
        assert result.prs_created == 0
        assert result.prs_skipped == 0
        assert result.errors == []
