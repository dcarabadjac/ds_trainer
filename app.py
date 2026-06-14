from pathlib import Path

import streamlit as st

from db.database import (
    initialize_database,
    save_attempt,
    save_leetcode_progress_snapshot,
)
from app_services.ai_feedback import get_placeholder_feedback
from app_services.leetcode_client import (
    LeetCodeAPIUnavailableError,
    LeetCodeClientError,
    LeetCodeTimeoutError,
    LeetCodeUserNotFoundError,
    fetch_leetcode_progress,
)
from app_services.progress_service import get_dashboard_data, update_today_progress
from app_utils.problem_loader import get_topics, load_problems


PROBLEMS_PATH = Path("data/problems.json")
LEETCODE_USERNAME = "denis_mipt"


def main() -> None:
    st.set_page_config(
        page_title="DS Interview Trainer",
        page_icon=":bar_chart:",
        layout="wide",
    )

    initialize_database()

    st.title("DS Interview Trainer")
    st.write("A focused study dashboard for moving from Data Analyst to Data Scientist.")

    show_learning_dashboard()

    st.divider()
    show_interview_practice()


def show_learning_dashboard() -> None:
    """Render today's study plan and weekly progress."""
    dashboard_data = get_dashboard_data()
    daily_df = dashboard_data["daily_progress"]
    weekly_df = dashboard_data["weekly_progress"]
    burnup_df = dashboard_data["leetcode_burnup"]

    st.header("Weekly Progress")

    overview_column, score_column, leetcode_column = st.columns(3)
    overview_column.metric(
        "Weekly completion",
        f"{dashboard_data['weekly_completion_percent']:.1f}%",
    )
    score_column.metric(
        "Interview Readiness Score",
        f"{dashboard_data['readiness_score']:.1f} / 100",
    )
    leetcode_column.caption(f"LeetCode: `{LEETCODE_USERNAME}`")
    if leetcode_column.button(
        "Check for updates",
        type="primary",
        key="check_leetcode_updates_top",
        use_container_width=True,
    ):
        check_leetcode_updates()

    st.progress(dashboard_data["weekly_completion_percent"] / 100)

    with st.form("daily_progress_form"):
        progress_values = {}
        activity_columns = st.columns(4)

        daily_values = daily_df.set_index("activity")["completed"].to_dict()

        for column, row in zip(activity_columns, weekly_df.to_dict("records")):
            with column:
                with st.container(border=True):
                    is_automatic_activity = row["activity"] in {"LeetCode", "ML Theory"}
                    st.subheader(row["activity"])
                    st.caption(
                        f"{row['completed']:g} / {row['target']:g} {row['unit']} this week"
                    )
                    st.progress(row["completion_percent"] / 100)
                    if is_automatic_activity:
                        st.caption("Updated from the dedicated progress page.")
                    else:
                        progress_values[row["activity"]] = st.number_input(
                            f"Today's completed {row['unit']}",
                            min_value=0.0,
                            value=float(daily_values.get(row["activity"], 0.0)),
                            step=0.5,
                            key=f"completed_{row['activity']}",
                        )

        submitted = st.form_submit_button("Save today's progress", type="primary")

    if submitted:
        update_today_progress(progress_values)
        st.success("Today's progress saved.")
        st.rerun()

    st.caption(
        f"Week of {dashboard_data['week_start']} through {dashboard_data['week_end']}"
    )

    weekly_chart_df = weekly_df.set_index("activity")[["completion_percent"]]
    st.bar_chart(weekly_chart_df)

    st.subheader("LeetCode Weekly Burn-up")
    burnup_chart_df = burnup_df.set_index("date")[
        ["target cumulative", "actual cumulative"]
    ]
    st.line_chart(burnup_chart_df)


def check_leetcode_updates() -> None:
    """Fetch and save the latest LeetCode snapshot from the home page."""
    with st.spinner("Checking LeetCode updates..."):
        try:
            snapshot = fetch_leetcode_progress(LEETCODE_USERNAME)
        except LeetCodeUserNotFoundError:
            st.error("LeetCode username was not found.")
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
    st.success("LeetCode progress updated.")
    st.rerun()


def show_interview_practice() -> None:
    """Render the original interview problem practice area."""
    st.header("Interview Practice")

    problems = load_problems(PROBLEMS_PATH)

    if not problems:
        st.warning("No problems found. Add problems to data/problems.json.")
        return

    topics = get_topics(problems)

    selected_topic = st.selectbox("Choose a topic", topics)

    topic_problems = [
        problem for problem in problems if problem["topic"] == selected_topic
    ]

    problem_titles = [problem["title"] for problem in topic_problems]
    selected_title = st.selectbox("Choose a problem", problem_titles)

    selected_problem = next(
        problem for problem in topic_problems if problem["title"] == selected_title
    )

    st.subheader(selected_problem["title"])
    st.caption(f"Topic: {selected_problem['topic']}")
    st.write(selected_problem["statement"])

    user_answer = st.text_area(
        "Write your solution",
        height=240,
        placeholder="Explain your approach, assumptions, and final answer here.",
    )

    if st.button("Check solution", type="primary"):
        if not user_answer.strip():
            st.error("Please write a solution before checking it.")
            return

        save_attempt(
            problem_id=selected_problem["id"],
            user_answer=user_answer,
        )

        feedback = get_placeholder_feedback()
        st.success("Attempt saved.")
        st.info(feedback)


if __name__ == "__main__":
    main()
