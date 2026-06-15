from datetime import datetime

import pandas as pd
import streamlit as st

from db.database import initialize_database, save_leetcode_progress_snapshot
from app_services.leetcode_client import (
    LeetCodeAPIUnavailableError,
    LeetCodeClientError,
    LeetCodeTimeoutError,
    LeetCodeUserNotFoundError,
    fetch_leetcode_progress,
)


LEETCODE_USERNAME = "denis_mipt"


def render_page() -> None:
    """Render the LeetCode progress page."""
    initialize_database()

    st.title("LeetCode Progress")
    st.write("Fetch LeetCode progress and save a snapshot for interview tracking.")
    st.caption(
        "After solving problems on LeetCode, fetch progress here so the home "
        "dashboard can record the latest snapshot."
    )
    st.caption(f"Using LeetCode username: `{LEETCODE_USERNAME}`")

    if st.button("Fetch progress", type="primary"):
        with st.spinner("Fetching LeetCode progress..."):
            try:
                snapshot = fetch_leetcode_progress(LEETCODE_USERNAME)
            except LeetCodeUserNotFoundError:
                st.error("Username not found. Please check the LeetCode username.")
                return
            except LeetCodeTimeoutError:
                st.error("The LeetCode API timed out. Please try again in a moment.")
                return
            except LeetCodeAPIUnavailableError:
                st.error("The LeetCode API is unavailable. Please try again later.")
                return
            except LeetCodeClientError as error:
                st.error(str(error))
                return

        save_leetcode_progress_snapshot(
            username=snapshot["username"],
            snapshot=snapshot,
        )

        st.success("Progress snapshot saved.")
        show_metrics(snapshot["metrics"])
        show_solved_distribution(snapshot)
        show_recent_activity(snapshot)


def show_metrics(metrics: dict) -> None:
    """Display the main LeetCode progress metrics."""
    total_column, easy_column, medium_column, hard_column, rate_column = st.columns(5)

    total_column.metric("Total solved", metrics["total_solved"])
    easy_column.metric("Easy solved", metrics["easy_solved"])
    medium_column.metric("Medium solved", metrics["medium_solved"])
    hard_column.metric("Hard solved", metrics["hard_solved"])

    acceptance_rate = metrics["acceptance_rate"]
    if acceptance_rate is None:
        rate_column.metric("Acceptance rate", "N/A")
    else:
        rate_column.metric("Acceptance rate", f"{acceptance_rate:.2f}%")


def show_recent_activity(snapshot: dict) -> None:
    """Display fetched LeetCode data in simple expandable sections."""
    show_optional_data_warning("Recent submissions", snapshot["recent_submissions"])
    show_optional_data_warning("Accepted submissions", snapshot["accepted_submissions"])
    show_optional_data_warning("Skill stats", snapshot["skill_stats"])

    recent_submissions = _as_list(snapshot["recent_submissions"], "submissions")
    accepted_submissions = _as_list(snapshot["accepted_submissions"], "submissions")

    st.subheader("Recent submissions")
    show_submission_table(recent_submissions)

    st.subheader("Accepted submissions")
    show_submission_table(accepted_submissions)

    show_skill_stats_chart(snapshot["skill_stats"])


def show_solved_distribution(snapshot: dict) -> None:
    """Show daily solved-problem distribution by difficulty."""
    submissions = _as_list(snapshot["accepted_submissions"], "submissions")
    difficulty_df = build_distribution_data(submissions)

    st.subheader("Solved Distribution")
    st.write("By difficulty per day")

    if difficulty_df.empty:
        st.info("No accepted submission data available for this chart.")
        return

    difficulty_chart_df = difficulty_df.pivot_table(
        index="date",
        columns="difficulty",
        values="solved",
        aggfunc="sum",
        fill_value=0,
    )
    st.bar_chart(difficulty_chart_df)


def show_skill_stats_chart(skill_stats: dict) -> None:
    """Display skill stats as a chart instead of raw JSON."""
    st.subheader("Skill Stats")

    skill_stats_df = build_skill_stats_dataframe(skill_stats)
    if skill_stats_df.empty:
        st.info("No skill stats available yet.")
        return

    chart_df = skill_stats_df.pivot_table(
        index="tag_name",
        columns="level",
        values="problems_solved",
        aggfunc="sum",
        fill_value=0,
    )
    st.bar_chart(chart_df)


def build_skill_stats_dataframe(skill_stats: dict) -> pd.DataFrame:
    """Convert LeetCode skill stats into a chart-ready dataframe."""
    if not isinstance(skill_stats, dict) or skill_stats.get("error"):
        return pd.DataFrame()

    rows = []
    for level, tags in skill_stats.items():
        if not isinstance(tags, list):
            continue

        for tag in tags:
            rows.append(
                {
                    "level": level,
                    "tag_name": tag.get("tagName", "Unknown"),
                    "problems_solved": tag.get("problemsSolved", 0),
                }
            )

    return pd.DataFrame(rows)


def build_distribution_data(submissions: list[dict]) -> pd.DataFrame:
    """Build chart-ready difficulty data from accepted submissions."""
    seen_problems = set()
    difficulty_rows = []

    for submission in submissions:
        problem_id = submission.get("titleSlug") or submission.get("title")
        solved_date = get_submission_date(submission)

        if problem_id is None or solved_date is None:
            continue

        solved_key = (problem_id, solved_date)
        if solved_key in seen_problems:
            continue
        seen_problems.add(solved_key)

        difficulty = submission.get("difficulty") or "Unknown"
        difficulty_rows.append(
            {
                "date": solved_date,
                "difficulty": difficulty,
                "solved": 1,
            }
        )

    return pd.DataFrame(difficulty_rows)


def get_submission_date(submission: dict) -> str | None:
    """Return YYYY-MM-DD for a LeetCode submission timestamp."""
    timestamp = submission.get("timestamp")
    if timestamp is None:
        return None

    try:
        return datetime.fromtimestamp(int(timestamp)).date().isoformat()
    except (TypeError, ValueError):
        return None


def show_optional_data_warning(section_name: str, data: dict) -> None:
    """Show a warning when an optional API section could not be loaded."""
    if isinstance(data, dict) and data.get("error"):
        st.warning(f"{section_name} could not be loaded: {data['error']}")


def show_submission_table(submissions: list[dict]) -> None:
    """Show a submissions table when the API returns list-like data."""
    if not submissions:
        st.info("No submission data returned.")
        return

    table_rows = []
    for submission in submissions:
        table_rows.append(
            {
                "Title": submission.get("title") or submission.get("titleSlug"),
                "Status": submission.get("statusDisplay") or submission.get("status"),
                "Difficulty": submission.get("difficulty", "Unknown"),
                "Topics": ", ".join(submission.get("topic_tags", ["Unknown"])),
                "Language": submission.get("lang"),
                "Timestamp": submission.get("timestamp"),
            }
        )

    st.dataframe(table_rows, use_container_width=True, hide_index=True)


def _as_list(data: dict, preferred_key: str) -> list[dict]:
    """Return list data from common API response shapes."""
    if isinstance(data, list):
        return data

    value = data.get(preferred_key)
    if isinstance(value, list):
        return value

    for item in data.values():
        if isinstance(item, list):
            return item

    return []


def main() -> None:
    """Run this page directly for local page-only debugging."""
    st.set_page_config(
        page_title="LeetCode Progress | DS Interview Trainer",
        page_icon=":bar_chart:",
        layout="wide",
    )
    render_page()


if __name__ == "__main__":
    main()
