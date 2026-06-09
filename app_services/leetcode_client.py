import time
from typing import Any
from urllib.parse import quote

import requests


BASE_URL = "https://alfa-leetcode-api.onrender.com"
REQUEST_TIMEOUT_SECONDS = 10
MAX_REQUEST_ATTEMPTS = 3


class LeetCodeClientError(Exception):
    """Base error for LeetCode API client problems."""


class LeetCodeUserNotFoundError(LeetCodeClientError):
    """Raised when the LeetCode username cannot be found."""


class LeetCodeAPIUnavailableError(LeetCodeClientError):
    """Raised when the LeetCode API is unavailable."""


class LeetCodeTimeoutError(LeetCodeClientError):
    """Raised when the LeetCode API request times out."""


def fetch_leetcode_progress(username: str) -> dict[str, Any]:
    """Fetch profile, solved stats, submissions, calendar, and skill data."""
    cleaned_username = username.strip()

    profile = _get_json(f"/{cleaned_username}")
    solved = _get_json(f"/{cleaned_username}/solved")
    recent_submissions = _get_optional_json(
        f"/{cleaned_username}/submission?limit=20"
    )
    accepted_submissions = _get_optional_json(
        f"/{cleaned_username}/acSubmission?limit=20"
    )
    accepted_submissions = _add_problem_details_to_submissions(accepted_submissions)
    calendar = _get_optional_json(f"/{cleaned_username}/calendar")
    skill_stats = _get_optional_json(f"/{cleaned_username}/skill")

    snapshot = {
        "username": cleaned_username,
        "profile": profile,
        "solved": solved,
        "recent_submissions": recent_submissions,
        "accepted_submissions": accepted_submissions,
        "calendar": calendar,
        "skill_stats": skill_stats,
    }
    snapshot["metrics"] = _extract_metrics(profile=profile, solved=solved)

    return snapshot


def _get_json(path: str) -> dict[str, Any]:
    """Make one request to the alfa LeetCode API."""
    url = f"{BASE_URL}{path}"

    for attempt_number in range(1, MAX_REQUEST_ATTEMPTS + 1):
        try:
            response = requests.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
            break
        except requests.Timeout as error:
            if attempt_number == MAX_REQUEST_ATTEMPTS:
                raise LeetCodeTimeoutError(
                    "The LeetCode API request timed out."
                ) from error
            _pause_before_retry(attempt_number)
        except requests.ConnectionError as error:
            if attempt_number == MAX_REQUEST_ATTEMPTS:
                raise LeetCodeAPIUnavailableError(
                    "Could not connect to the LeetCode API. "
                    "Check your internet connection or try again later."
                ) from error
            _pause_before_retry(attempt_number)
        except requests.RequestException as error:
            raise LeetCodeAPIUnavailableError(
                "The LeetCode API request failed."
            ) from error

    if response.status_code == 404:
        raise LeetCodeUserNotFoundError("LeetCode username was not found.")

    if response.status_code >= 500:
        raise LeetCodeAPIUnavailableError("The LeetCode API is unavailable.")

    if response.status_code >= 400:
        raise LeetCodeClientError(
            f"The LeetCode API returned status {response.status_code}."
        )

    try:
        data = response.json()
    except ValueError as error:
        raise LeetCodeAPIUnavailableError(
            "The LeetCode API returned an invalid response."
        ) from error

    if _looks_like_missing_user(data):
        raise LeetCodeUserNotFoundError("LeetCode username was not found.")

    return data


def _get_optional_json(path: str) -> dict[str, Any]:
    """Fetch optional data without failing the whole progress page."""
    try:
        return _get_json(path)
    except LeetCodeClientError as error:
        return {"error": str(error)}


def _add_problem_details_to_submissions(data: dict[str, Any]) -> dict[str, Any]:
    """Add difficulty and topic tags to accepted submission rows when available."""
    submissions = _extract_submission_rows(data)

    for submission in submissions:
        title_slug = submission.get("titleSlug")
        if not title_slug:
            continue

        problem = _get_optional_json(f"/select?titleSlug={quote(title_slug)}")
        if problem.get("error"):
            submission["difficulty"] = "Unknown"
            submission["topic_tags"] = ["Unknown"]
            continue

        submission["difficulty"] = problem.get("difficulty", "Unknown")
        submission["topic_tags"] = _extract_topic_names(problem)

    return data


def _extract_submission_rows(data: Any) -> list[dict[str, Any]]:
    """Return submission rows from common alfa API response shapes."""
    if isinstance(data, list):
        return data

    if not isinstance(data, dict):
        return []

    for key in ["submission", "submissions"]:
        value = data.get(key)
        if isinstance(value, list):
            return value

    for value in data.values():
        if isinstance(value, list):
            return value

    return []


def _extract_topic_names(problem: dict[str, Any]) -> list[str]:
    """Return readable topic names from a problem-detail response."""
    topic_tags = problem.get("topicTags") or problem.get("topic_tags") or []
    topic_names = []

    for tag in topic_tags:
        if isinstance(tag, dict):
            topic_names.append(tag.get("name") or tag.get("slug") or "Unknown")
        elif isinstance(tag, str):
            topic_names.append(tag)

    return topic_names or ["Unknown"]


def _extract_metrics(profile: dict[str, Any], solved: dict[str, Any]) -> dict[str, Any]:
    """Create the app's main progress metrics from API responses."""
    total_solved = _first_int(solved, ["totalSolved", "solvedProblem", "total_solved"])
    easy_solved = _first_int(solved, ["easySolved", "easy_solved"])
    medium_solved = _first_int(solved, ["mediumSolved", "medium_solved"])
    hard_solved = _first_int(solved, ["hardSolved", "hard_solved"])

    if total_solved == 0:
        total_solved = _first_int(profile, ["totalSolved", "solvedProblem"])
    if easy_solved == 0:
        easy_solved = _first_int(profile, ["easySolved"])
    if medium_solved == 0:
        medium_solved = _first_int(profile, ["mediumSolved"])
    if hard_solved == 0:
        hard_solved = _first_int(profile, ["hardSolved"])

    acceptance_rate = _extract_acceptance_rate(profile=profile, solved=solved)

    return {
        "total_solved": total_solved,
        "easy_solved": easy_solved,
        "medium_solved": medium_solved,
        "hard_solved": hard_solved,
        "acceptance_rate": acceptance_rate,
    }


def _extract_acceptance_rate(
    profile: dict[str, Any],
    solved: dict[str, Any],
) -> float | None:
    """Return an acceptance rate percentage when the API provides enough data."""
    direct_rate = _first_float(profile, ["acceptanceRate", "acceptance_rate"])
    if direct_rate is not None:
        return direct_rate

    direct_rate = _first_float(solved, ["acceptanceRate", "acceptance_rate"])
    if direct_rate is not None:
        return direct_rate

    accepted = _find_submission_count(solved.get("acSubmissionNum"))
    submitted = _find_submission_count(solved.get("totalSubmissionNum"))

    if accepted is None or submitted in (None, 0):
        return None

    return round((accepted / submitted) * 100, 2)


def _find_submission_count(submission_stats: Any) -> int | None:
    """Find the all-difficulty submission count from a stats list."""
    if not isinstance(submission_stats, list):
        return None

    for item in submission_stats:
        if not isinstance(item, dict):
            continue

        difficulty = str(item.get("difficulty", "")).lower()
        if difficulty in {"all", "total"}:
            return _safe_int(item.get("submissions") or item.get("count"))

    return None


def _first_int(data: dict[str, Any], keys: list[str]) -> int:
    """Return the first integer value found for the provided keys."""
    for key in keys:
        value = _safe_int(data.get(key))
        if value is not None:
            return value

    return 0


def _first_float(data: dict[str, Any], keys: list[str]) -> float | None:
    """Return the first float value found for the provided keys."""
    for key in keys:
        value = data.get(key)
        if value is None:
            continue

        try:
            return float(value)
        except (TypeError, ValueError):
            continue

    return None


def _safe_int(value: Any) -> int | None:
    """Convert a value to an integer when possible."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _looks_like_missing_user(data: dict[str, Any]) -> bool:
    """Detect common not-found responses from community API wrappers."""
    message = str(data.get("message") or data.get("error") or "").lower()
    return "not found" in message or "user does not exist" in message


def _pause_before_retry(attempt_number: int) -> None:
    """Wait briefly before retrying a transient API failure."""
    time.sleep(attempt_number)
