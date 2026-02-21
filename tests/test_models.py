"""Tests for Peewee models."""

import datetime

import pytest
from peewee import IntegrityError

from understandup.models import Developer, PullRequest, Repository, Setting


class TestSetting:
    """Tests for the Setting model."""

    def test_create_setting(self) -> None:
        Setting.create(key="test_key", value="test_value")
        s = Setting.get(Setting.key == "test_key")
        assert s.value == "test_value"

    def test_unique_key_constraint(self) -> None:
        Setting.create(key="unique_key", value="value1")
        with pytest.raises(IntegrityError):
            Setting.create(key="unique_key", value="value2")

    def test_update_setting(self) -> None:
        Setting.create(key="update_me", value="old")
        Setting.update(value="new").where(Setting.key == "update_me").execute()
        s = Setting.get(Setting.key == "update_me")
        assert s.value == "new"


class TestRepository:
    """Tests for the Repository model."""

    def test_create_repository(self) -> None:
        repo = Repository.create(full_name="org/repo")
        assert repo.full_name == "org/repo"
        assert repo.last_synced_at is None

    def test_unique_full_name(self) -> None:
        Repository.create(full_name="org/repo")
        with pytest.raises(IntegrityError):
            Repository.create(full_name="org/repo")

    def test_set_last_synced(self) -> None:
        repo = Repository.create(full_name="org/repo")
        now = datetime.datetime.now()
        repo.last_synced_at = now
        repo.save()
        refreshed = Repository.get_by_id(repo.id)
        assert refreshed.last_synced_at is not None


class TestDeveloper:
    """Tests for the Developer model."""

    def test_create_developer(self) -> None:
        dev = Developer.create(display_name="Jane Smith", github_username="janesmith")
        assert dev.display_name == "Jane Smith"
        assert dev.github_username == "janesmith"

    def test_unique_github_username(self) -> None:
        Developer.create(display_name="Jane", github_username="janesmith")
        with pytest.raises(IntegrityError):
            Developer.create(display_name="Other Jane", github_username="janesmith")

    def test_delete_developer(self) -> None:
        dev = Developer.create(display_name="Temp", github_username="temp")
        dev_id = dev.id
        Developer.delete_by_id(dev_id)
        assert Developer.select().where(Developer.id == dev_id).count() == 0


class TestPullRequest:
    """Tests for the PullRequest model."""

    def test_create_pull_request(self) -> None:
        repo = Repository.create(full_name="org/repo")
        dev = Developer.create(display_name="Jane", github_username="jane")
        pr = PullRequest.create(
            repo=repo,
            developer=dev,
            github_id=12345,
            title="Fix bug in auth",
            body="This PR fixes the auth bug.",
            merged_at=datetime.datetime.now(),
            html_url="https://github.com/org/repo/pull/1",
        )
        assert pr.title == "Fix bug in auth"
        assert pr.ai_summary is None

    def test_unique_github_id(self) -> None:
        repo = Repository.create(full_name="org/repo")
        dev = Developer.create(display_name="Jane", github_username="jane")
        PullRequest.create(
            repo=repo,
            developer=dev,
            github_id=99999,
            title="PR 1",
            merged_at=datetime.datetime.now(),
            html_url="https://github.com/org/repo/pull/1",
        )
        with pytest.raises(IntegrityError):
            PullRequest.create(
                repo=repo,
                developer=dev,
                github_id=99999,
                title="PR 2",
                merged_at=datetime.datetime.now(),
                html_url="https://github.com/org/repo/pull/2",
            )

    def test_cascade_delete_repo(self) -> None:
        """Deleting a repo should cascade-delete its PRs."""
        repo = Repository.create(full_name="org/repo")
        dev = Developer.create(display_name="Jane", github_username="jane")
        PullRequest.create(
            repo=repo,
            developer=dev,
            github_id=111,
            title="Some PR",
            merged_at=datetime.datetime.now(),
            html_url="https://github.com/org/repo/pull/1",
        )
        assert PullRequest.select().count() == 1
        repo.delete_instance(recursive=True)
        assert PullRequest.select().count() == 0

    def test_pr_backref_on_developer(self) -> None:
        repo = Repository.create(full_name="org/repo")
        dev = Developer.create(display_name="Jane", github_username="jane")
        PullRequest.create(
            repo=repo,
            developer=dev,
            github_id=222,
            title="Feature work",
            merged_at=datetime.datetime.now(),
            html_url="https://github.com/org/repo/pull/2",
        )
        prs = list(dev.prs)
        assert len(prs) == 1
        assert prs[0].title == "Feature work"
