"""Tests for the AI summarization service."""

from __future__ import annotations

import datetime
from unittest.mock import MagicMock, patch

from understandup.models import Developer, PullRequest, Repository
from understandup.summarizer import (
    DeveloperSummary,
    SummarizeResult,
    _build_prompt,
    _format_pr_list,
    get_unsummarized_prs,
    summarize_all,
    summarize_developer,
)

UTC = datetime.UTC
NOW = datetime.datetime.now(tz=UTC)
ONE_HOUR_AGO = NOW - datetime.timedelta(hours=1)


def _create_fixtures() -> tuple[Repository, Developer, Developer]:
    """Create common test fixtures."""
    repo = Repository.create(full_name="org/repo")
    alice = Developer.create(display_name="Alice Smith", github_username="alice")
    bob = Developer.create(display_name="Bob Jones", github_username="bob")
    return repo, alice, bob


class TestFormatPrList:
    """Tests for _format_pr_list."""

    def test_formats_title_and_body(self) -> None:
        repo = Repository.create(full_name="org/repo")
        dev = Developer.create(display_name="Alice", github_username="alice")
        pr = PullRequest.create(
            repo=repo,
            developer=dev,
            github_id=1,
            title="Fix login bug",
            body="Resolved the auth timeout issue",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/1",
        )
        result = _format_pr_list([pr])
        assert "Fix login bug" in result
        assert "Resolved the auth timeout issue" in result

    def test_handles_empty_body(self) -> None:
        repo = Repository.create(full_name="org/repo")
        dev = Developer.create(display_name="Alice", github_username="alice")
        pr = PullRequest.create(
            repo=repo,
            developer=dev,
            github_id=1,
            title="Quick fix",
            body=None,
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/1",
        )
        result = _format_pr_list([pr])
        assert "Quick fix" in result
        assert ": " not in result  # No body separator

    def test_truncates_long_body(self) -> None:
        repo = Repository.create(full_name="org/repo")
        dev = Developer.create(display_name="Alice", github_username="alice")
        pr = PullRequest.create(
            repo=repo,
            developer=dev,
            github_id=1,
            title="Big PR",
            body="x" * 500,
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/1",
        )
        result = _format_pr_list([pr])
        # Body should be truncated to 200 chars
        assert len(result) < 500


class TestBuildPrompt:
    """Tests for _build_prompt."""

    def test_includes_system_and_user_messages(self) -> None:
        repo = Repository.create(full_name="org/repo")
        dev = Developer.create(display_name="Alice", github_username="alice")
        pr = PullRequest.create(
            repo=repo,
            developer=dev,
            github_id=1,
            title="Fix bug",
            body="Fixed it",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/1",
        )
        messages = _build_prompt("Alice Smith", [pr])

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert messages[1]["role"] == "user"
        assert "Alice Smith" in messages[1]["content"]
        assert "Fix bug" in messages[1]["content"]


class TestGetUnsummarizedPrs:
    """Tests for get_unsummarized_prs."""

    def test_returns_only_unsummarized(self) -> None:
        repo, alice, _bob = _create_fixtures()

        # Unsummarized PR
        PullRequest.create(
            repo=repo,
            developer=alice,
            github_id=1,
            title="PR 1",
            body="",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/1",
        )
        # Already summarized PR
        PullRequest.create(
            repo=repo,
            developer=alice,
            github_id=2,
            title="PR 2",
            body="",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/2",
            ai_summary="Already summarized.",
        )

        grouped = get_unsummarized_prs()
        assert alice in grouped
        assert len(grouped[alice]) == 1
        assert grouped[alice][0].title == "PR 1"

    def test_groups_by_developer(self) -> None:
        repo, alice, bob = _create_fixtures()

        PullRequest.create(
            repo=repo,
            developer=alice,
            github_id=1,
            title="Alice PR",
            body="",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/1",
        )
        PullRequest.create(
            repo=repo,
            developer=bob,
            github_id=2,
            title="Bob PR",
            body="",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/2",
        )

        grouped = get_unsummarized_prs()
        assert len(grouped) == 2

    def test_excludes_old_prs(self) -> None:
        repo, alice, _bob = _create_fixtures()

        old_time = NOW - datetime.timedelta(days=5)
        PullRequest.create(
            repo=repo,
            developer=alice,
            github_id=1,
            title="Old PR",
            body="",
            merged_at=old_time,
            html_url="https://github.com/org/repo/pull/1",
        )

        grouped = get_unsummarized_prs(lookback_hours=24)
        assert len(grouped) == 0

    def test_empty_when_no_prs(self) -> None:
        grouped = get_unsummarized_prs()
        assert grouped == {}


class TestSummarizeDeveloper:
    """Tests for summarize_developer."""

    @patch("understandup.summarizer._complete")
    def test_generates_summary_and_stores(self, mock_complete: MagicMock) -> None:
        """Should call _complete and store the summary on each PR."""
        mock_complete.return_value = "Alice fixed auth bugs and improved caching."

        repo, alice, _bob = _create_fixtures()
        pr = PullRequest.create(
            repo=repo,
            developer=alice,
            github_id=1,
            title="Fix auth",
            body="Fixed timeout",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/1",
        )

        result = summarize_developer(alice, [pr])

        assert result.summary == "Alice fixed auth bugs and improved caching."
        assert result.error is None
        assert result.pr_count == 1
        mock_complete.assert_called_once()

        # Verify the summary was stored on the PR
        pr_refreshed = PullRequest.get_by_id(pr.get_id())
        assert pr_refreshed.ai_summary == "Alice fixed auth bugs and improved caching."

    @patch("understandup.summarizer._complete")
    def test_handles_completion_error(self, mock_complete: MagicMock) -> None:
        """Should capture the error and not crash."""
        mock_complete.side_effect = RuntimeError("Model not loaded")

        repo, alice, _bob = _create_fixtures()
        pr = PullRequest.create(
            repo=repo,
            developer=alice,
            github_id=1,
            title="Fix bug",
            body="",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/1",
        )

        result = summarize_developer(alice, [pr])

        assert result.error is not None
        assert "Model not loaded" in result.error
        assert result.summary == ""

        # PR should NOT have a summary
        pr_refreshed = PullRequest.get_by_id(pr.get_id())
        assert pr_refreshed.ai_summary is None

    def test_empty_prs_returns_empty_summary(self) -> None:
        _repo, alice, _bob = _create_fixtures()
        result = summarize_developer(alice, [])
        assert result.summary == ""
        assert result.pr_count == 0
        assert result.error is None


class TestComplete:
    """Tests for _complete routing logic."""

    @patch("understandup.summarizer._get_setting")
    @patch("understandup.llm_local.local_completion")
    def test_routes_to_local(
        self,
        mock_local: MagicMock,
        mock_setting: MagicMock,
    ) -> None:
        mock_setting.side_effect = lambda k: {"ai_provider": "local", "ai_model": ""}.get(k, "")
        mock_local.return_value = "Local summary."

        from understandup.summarizer import _complete

        result = _complete([{"role": "user", "content": "test"}])
        assert result == "Local summary."
        mock_local.assert_called_once()

    @patch("understandup.summarizer._get_setting")
    def test_routes_to_ollama(self, mock_setting: MagicMock) -> None:
        mock_setting.side_effect = lambda k: {
            "ai_provider": "ollama",
            "ai_model": "mistral",
        }.get(k, "")

        with patch("litellm.completion") as mock_litellm:
            mock_response = MagicMock()
            mock_response.choices[0].message.content = "Ollama summary."
            mock_litellm.return_value = mock_response

            from understandup.summarizer import _complete

            result = _complete([{"role": "user", "content": "test"}])
            assert result == "Ollama summary."
            mock_litellm.assert_called_once()
            call_kwargs = mock_litellm.call_args
            assert call_kwargs.kwargs["model"] == "ollama/mistral"

    @patch("understandup.summarizer._get_setting")
    def test_routes_to_openai(self, mock_setting: MagicMock) -> None:
        mock_setting.side_effect = lambda k: {
            "ai_provider": "openai",
            "ai_model": "gpt-4o-mini",
            "ai_api_key": "sk-test123",
        }.get(k, "")

        with patch("litellm.completion") as mock_litellm:
            mock_response = MagicMock()
            mock_response.choices[0].message.content = "OpenAI summary."
            mock_litellm.return_value = mock_response

            from understandup.summarizer import _complete

            result = _complete([{"role": "user", "content": "test"}])
            assert result == "OpenAI summary."
            call_kwargs = mock_litellm.call_args
            assert call_kwargs.kwargs["model"] == "gpt-4o-mini"
            assert call_kwargs.kwargs["api_key"] == "sk-test123"

    @patch("understandup.summarizer._get_setting")
    def test_raises_on_unknown_provider(self, mock_setting: MagicMock) -> None:
        mock_setting.side_effect = lambda k: {
            "ai_provider": "unknown",
            "ai_model": "",
        }.get(k, "")

        import pytest

        from understandup.summarizer import _complete

        with pytest.raises(ValueError, match="Unknown AI provider"):
            _complete([{"role": "user", "content": "test"}])


class TestSummarizeAll:
    """Tests for summarize_all."""

    @patch("understandup.summarizer._complete")
    def test_summarizes_all_developers(self, mock_complete: MagicMock) -> None:
        mock_complete.return_value = "Summary text."

        repo, alice, bob = _create_fixtures()
        PullRequest.create(
            repo=repo,
            developer=alice,
            github_id=1,
            title="Alice PR",
            body="",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/1",
        )
        PullRequest.create(
            repo=repo,
            developer=bob,
            github_id=2,
            title="Bob PR",
            body="",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/2",
        )

        result = summarize_all()

        assert len(result.summaries) == 2
        assert result.total_prs == 2
        assert result.total_summarized == 2
        assert result.total_errors == 0

    def test_returns_empty_when_no_prs(self) -> None:
        result = summarize_all()
        assert result.summaries == []
        assert result.total_prs == 0

    @patch("understandup.summarizer._complete")
    def test_counts_errors(self, mock_complete: MagicMock) -> None:
        mock_complete.side_effect = RuntimeError("fail")

        repo, alice, _bob = _create_fixtures()
        PullRequest.create(
            repo=repo,
            developer=alice,
            github_id=1,
            title="PR",
            body="",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/1",
        )

        result = summarize_all()

        assert result.total_errors == 1
        assert result.total_summarized == 0

    @patch("understandup.summarizer._complete")
    def test_on_progress_callback(self, mock_complete: MagicMock) -> None:
        """on_progress is called with per-developer status messages."""
        mock_complete.return_value = "Summary."

        repo, alice, bob = _create_fixtures()
        PullRequest.create(
            repo=repo,
            developer=alice,
            github_id=1,
            title="Alice PR",
            body="",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/1",
        )
        PullRequest.create(
            repo=repo,
            developer=bob,
            github_id=2,
            title="Bob PR",
            body="",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/2",
        )

        progress_messages: list[str] = []
        summarize_all(on_progress=progress_messages.append)

        assert len(progress_messages) == 2
        assert "1/2" in progress_messages[0]
        assert "2/2" in progress_messages[1]

    @patch("understandup.summarizer._complete")
    def test_on_progress_not_called_when_none(self, mock_complete: MagicMock) -> None:
        """summarize_all works fine when on_progress is not provided."""
        mock_complete.return_value = "Summary."

        repo, alice, _bob = _create_fixtures()
        PullRequest.create(
            repo=repo,
            developer=alice,
            github_id=1,
            title="PR",
            body="",
            merged_at=ONE_HOUR_AGO,
            html_url="https://github.com/org/repo/pull/1",
        )

        # Should not raise — on_progress defaults to None
        result = summarize_all()
        assert result.total_summarized == 1


class TestDataclasses:
    """Tests for dataclass defaults."""

    def test_developer_summary_defaults(self) -> None:
        ds = DeveloperSummary(
            developer_name="Alice",
            github_username="alice",
            pr_count=0,
            summary="",
        )
        assert ds.error is None

    def test_summarize_result_defaults(self) -> None:
        sr = SummarizeResult()
        assert sr.summaries == []
        assert sr.total_prs == 0
        assert sr.total_summarized == 0
        assert sr.total_errors == 0
