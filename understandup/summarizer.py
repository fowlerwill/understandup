"""AI summarization service for developer PR activity.

Groups merged PRs by developer and generates concise summaries using
the configured AI provider (local llama-cpp, Ollama, or OpenAI).
"""

from __future__ import annotations

import datetime
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

from understandup.crypto import decrypt
from understandup.models import Developer, PullRequest, Setting

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a concise technical writer for an engineering team. "
    "When given a list of merged pull requests, summarize the technical "
    "progress into exactly 2 sentences suitable for a Product Manager. "
    "Focus on what was accomplished, not implementation details."
)

USER_PROMPT_TEMPLATE = (
    "Summarize the technical progress made by {dev_name} in the "
    "following merged pull requests:\n\n{pr_list}"
)


def _get_setting(key: str) -> str:
    """Get a decrypted setting value, or empty string if not found."""
    try:
        setting = Setting.get(Setting.key == key)
        return decrypt(setting.value)
    except Setting.DoesNotExist:
        return ""


def _format_pr_list(prs: list[PullRequest]) -> str:
    """Format a list of PRs into a readable block for the prompt."""
    lines: list[str] = []
    for pr in prs:
        body_snippet = (pr.body or "")[:200].strip()
        line = f"- {pr.title}"
        if body_snippet:
            line += f": {body_snippet}"
        lines.append(line)
    return "\n".join(lines)


def _build_prompt(dev_name: str, prs: list[PullRequest]) -> list[dict[str, str]]:
    """Build the chat messages for summarization."""
    pr_list = _format_pr_list(prs)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": USER_PROMPT_TEMPLATE.format(dev_name=dev_name, pr_list=pr_list),
        },
    ]


def _complete(messages: list[dict[str, str]]) -> str:
    """Route the completion to the configured AI provider.

    - local: uses llama-cpp-python in-process
    - ollama: uses LiteLLM with ollama/ prefix
    - openai: uses LiteLLM with openai/ prefix

    Returns:
        The assistant's response text.
    """
    provider = _get_setting("ai_provider") or "local"
    model = _get_setting("ai_model")

    if provider == "local":
        from understandup.llm_local import local_completion

        return local_completion(messages)

    # Ollama and OpenAI go through LiteLLM
    import litellm

    if provider == "ollama":
        model_name = f"ollama/{model or 'mistral'}"
        response = litellm.completion(
            model=model_name,
            messages=messages,
            max_tokens=200,
            temperature=0.3,
        )
    elif provider == "openai":
        model_name = model or "gpt-4o-mini"
        api_key = _get_setting("ai_api_key")
        response = litellm.completion(
            model=model_name,
            messages=messages,
            max_tokens=200,
            temperature=0.3,
            api_key=api_key,
        )
    else:
        msg = f"Unknown AI provider: {provider}"
        raise ValueError(msg)

    content: str = response.choices[0].message.content or ""
    return content.strip()


@dataclass
class DeveloperSummary:
    """Summary result for a single developer."""

    developer_name: str
    github_username: str
    pr_count: int
    summary: str
    error: str | None = None


@dataclass
class SummarizeResult:
    """Result of summarizing all developer activity."""

    summaries: list[DeveloperSummary] = field(default_factory=list)
    total_prs: int = 0
    total_summarized: int = 0
    total_errors: int = 0


def get_unsummarized_prs(
    since: datetime.datetime | None = None,
    lookback_hours: int = 24,
) -> dict[Developer, list[PullRequest]]:
    """Group unsummarized PRs by developer.

    Args:
        since: Only include PRs merged after this time.
               If None, uses lookback_hours from now.
        lookback_hours: Hours to look back if since is not provided.

    Returns:
        Dict mapping Developer instances to their unsummarized PRs.
    """
    if since is None:
        since = datetime.datetime.now(tz=datetime.UTC) - datetime.timedelta(
            hours=lookback_hours,
        )

    query = (
        PullRequest.select()
        .where(
            (PullRequest.merged_at >= since) & (PullRequest.ai_summary.is_null()),
        )
        .order_by(PullRequest.merged_at.desc())
    )

    grouped: dict[Developer, list[PullRequest]] = {}
    for pr in query:
        dev = pr.developer
        grouped.setdefault(dev, []).append(pr)

    return grouped


def summarize_developer(
    developer: Developer,
    prs: list[PullRequest],
) -> DeveloperSummary:
    """Generate an AI summary for a single developer's PRs.

    The summary is also stored on each PR's ai_summary field.

    Args:
        developer: The Developer ORM instance.
        prs: List of PullRequest instances to summarize.

    Returns:
        A DeveloperSummary with the result or error.
    """
    result = DeveloperSummary(
        developer_name=developer.display_name,
        github_username=developer.github_username,
        pr_count=len(prs),
        summary="",
    )

    if not prs:
        return result

    try:
        messages = _build_prompt(developer.display_name, prs)
        summary = _complete(messages)
        result.summary = summary

        # Store the summary on each PR
        for pr in prs:
            pr.ai_summary = summary
            pr.save()

        logger.info(
            "Summarized %d PRs for %s",
            len(prs),
            developer.display_name,
        )
    except Exception as exc:
        result.error = str(exc)
        logger.error(
            "Failed to summarize PRs for %s: %s",
            developer.display_name,
            exc,
        )

    return result


def summarize_all(
    since: datetime.datetime | None = None,
    lookback_hours: int = 24,
    on_progress: Callable[[str], None] | None = None,
) -> SummarizeResult:
    """Summarize all unsummarized PR activity grouped by developer.

    Args:
        since: Only include PRs merged after this time.
        lookback_hours: Hours to look back if since is not provided.
        on_progress: Optional callback invoked with a status string
                     before each developer is summarized.

    Returns:
        A SummarizeResult with per-developer summaries and totals.
    """
    grouped = get_unsummarized_prs(since=since, lookback_hours=lookback_hours)

    result = SummarizeResult()
    total_devs = len(grouped)

    for idx, (developer, prs) in enumerate(grouped.items(), start=1):
        if on_progress is not None:
            on_progress(f"Summarizing {idx}/{total_devs}: {developer.display_name}...")

        result.total_prs += len(prs)
        dev_summary = summarize_developer(developer, prs)
        result.summaries.append(dev_summary)

        if dev_summary.error:
            result.total_errors += 1
        else:
            result.total_summarized += len(prs)

    logger.info(
        "Summarization complete — %d developers, %d PRs summarized, %d errors",
        len(result.summaries),
        result.total_summarized,
        result.total_errors,
    )

    return result
