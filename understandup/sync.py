"""GitHub PR sync service.

Fetches merged pull requests from tracked repositories via the GitHub API,
filters them by tracked developers, and persists them to the local database.
Duplicates are avoided using the unique github_id constraint.
"""

from __future__ import annotations

import datetime
import logging
from dataclasses import dataclass, field

from github import Auth, Github
from github import PullRequest as GhPullRequest

from understandup.crypto import decrypt
from understandup.models import Developer, PullRequest, Repository, Setting

logger = logging.getLogger(__name__)

# Default lookback window when no last_synced_at is set
DEFAULT_LOOKBACK_HOURS = 24


@dataclass
class SyncResult:
    """Result of syncing a single repository."""

    repo_full_name: str
    prs_fetched: int = 0
    prs_created: int = 0
    prs_skipped: int = 0
    errors: list[str] = field(default_factory=list)


def _get_github_client() -> Github:
    """Build an authenticated PyGithub client from stored settings.

    Raises:
        ValueError: If no GitHub token is configured.
    """
    try:
        setting = Setting.get(Setting.key == "github_token")
        token = decrypt(setting.value)
    except Setting.DoesNotExist:
        token = ""

    if not token:
        msg = "GitHub token not configured. Add it in Settings."
        raise ValueError(msg)

    return Github(auth=Auth.Token(token))


def _get_tracked_usernames() -> set[str]:
    """Return the set of GitHub usernames we're tracking."""
    return {dev.github_username for dev in Developer.select()}


def _cutoff_time(
    last_synced_at: datetime.datetime | None,
    lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
) -> datetime.datetime:
    """Determine the cutoff time for fetching PRs.

    If the repo has been synced before, use that timestamp.
    Otherwise fall back to `lookback_hours` ago.
    """
    if last_synced_at is not None:
        return last_synced_at
    return datetime.datetime.now(tz=datetime.UTC) - datetime.timedelta(
        hours=lookback_hours,
    )


def sync_repo(
    repo_model: Repository,
    github_client: Github,
    tracked_usernames: set[str],
    lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
) -> SyncResult:
    """Sync merged PRs for a single repository.

    Fetches closed PRs sorted by recently updated, filters to those that:
    - Were actually merged (merged_at is not None)
    - Were merged after the cutoff time
    - Were authored by a tracked developer

    New PRs are inserted; existing ones (by github_id) are skipped.

    Args:
        repo_model: The Repository ORM instance.
        github_client: An authenticated PyGithub client.
        tracked_usernames: Set of GitHub usernames to filter by.
        lookback_hours: Hours to look back if repo has never been synced.

    Returns:
        A SyncResult with counts of fetched/created/skipped PRs.
    """
    result = SyncResult(repo_full_name=repo_model.full_name)
    cutoff = _cutoff_time(repo_model.last_synced_at, lookback_hours)

    logger.info(
        "Syncing %s — looking for PRs merged after %s",
        repo_model.full_name,
        cutoff.isoformat(),
    )

    try:
        gh_repo = github_client.get_repo(repo_model.full_name)
    except Exception as exc:
        error_msg = f"Failed to access repo {repo_model.full_name}: {exc}"
        logger.error(error_msg)
        result.errors.append(error_msg)
        return result

    # Fetch closed PRs sorted by most recently updated.
    # We iterate until we hit PRs updated before our cutoff.
    pulls = gh_repo.get_pulls(state="closed", sort="updated", direction="desc")

    for pr in pulls:
        # Early exit: if the PR was last updated before our cutoff,
        # all subsequent PRs will be even older.
        if pr.updated_at and _to_utc(pr.updated_at) < cutoff:
            break

        # Skip PRs that weren't merged
        if pr.merged_at is None:
            continue

        # Skip PRs merged before the cutoff
        if _to_utc(pr.merged_at) < cutoff:
            continue

        result.prs_fetched += 1

        # Filter by tracked developers
        pr_username = pr.user.login if pr.user else None
        if pr_username not in tracked_usernames:
            result.prs_skipped += 1
            continue

        # Persist the PR (skip duplicates)
        created = _upsert_pr(pr, repo_model, pr_username)
        if created:
            result.prs_created += 1
        else:
            result.prs_skipped += 1

    # Update last_synced_at
    now = datetime.datetime.now(tz=datetime.UTC)
    repo_model.last_synced_at = now
    repo_model.save()

    logger.info(
        "Synced %s — fetched=%d, created=%d, skipped=%d",
        repo_model.full_name,
        result.prs_fetched,
        result.prs_created,
        result.prs_skipped,
    )

    return result


def _to_utc(dt: datetime.datetime) -> datetime.datetime:
    """Ensure a datetime is UTC-aware for consistent comparison."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.UTC)
    return dt.astimezone(datetime.UTC)


def _upsert_pr(
    pr: GhPullRequest.PullRequest,
    repo_model: Repository,
    pr_username: str,
) -> bool:
    """Insert a PR if it doesn't already exist.

    Returns:
        True if a new record was created, False if it already existed.
    """
    # Check for existing record
    existing = PullRequest.select().where(PullRequest.github_id == pr.id).first()
    if existing is not None:
        return False

    # Look up the developer
    try:
        developer = Developer.get(Developer.github_username == pr_username)
    except Developer.DoesNotExist:
        # Shouldn't happen since we filtered by tracked_usernames,
        # but guard against race conditions.
        logger.warning("Developer %s not found, skipping PR #%s", pr_username, pr.number)
        return False

    PullRequest.create(
        repo=repo_model,
        developer=developer,
        github_id=pr.id,
        title=pr.title,
        body=pr.body or "",
        merged_at=pr.merged_at,
        html_url=pr.html_url,
    )
    return True


def sync_all(
    lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
) -> list[SyncResult]:
    """Sync all tracked repositories.

    Args:
        lookback_hours: Hours to look back for repos that have never been synced.

    Returns:
        A list of SyncResult objects, one per repository.
    """
    repos = list(Repository.select())
    if not repos:
        logger.info("No repositories configured — nothing to sync.")
        return []

    tracked_usernames = _get_tracked_usernames()
    if not tracked_usernames:
        logger.info("No developers configured — nothing to sync.")
        return []

    github_client = _get_github_client()
    results: list[SyncResult] = []

    for repo_model in repos:
        result = sync_repo(repo_model, github_client, tracked_usernames, lookback_hours)
        results.append(result)

    total_created = sum(r.prs_created for r in results)
    total_errors = sum(len(r.errors) for r in results)
    logger.info(
        "Sync complete — %d repos, %d new PRs, %d errors",
        len(results),
        total_created,
        total_errors,
    )

    return results
