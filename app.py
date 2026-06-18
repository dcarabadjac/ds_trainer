import streamlit as st

from db.database import (
    initialize_database,
    save_leetcode_progress_snapshot,
)
from app_services.leetcode_client import (
    LeetCodeAPIUnavailableError,
    LeetCodeClientError,
    LeetCodeTimeoutError,
    LeetCodeUserNotFoundError,
    fetch_leetcode_progress,
)
from app_services.progress_service import (
    build_historical_progress_chart,
    get_dashboard_data,
    update_today_progress,
)
from pages.LeetCode_Progress import render_page as render_leetcode_page
from pages.ML_Theory import render_page as render_ml_theory_page


LEETCODE_USERNAME = "denis_mipt"


def main() -> None:
    st.set_page_config(
        page_title="Main page | DS Interview Trainer",
        page_icon=":bar_chart:",
        layout="wide",
    )

    navigation = st.navigation(
        [
            st.Page(
                render_main_page,
                title="Main Page",
                icon=":material/home:",
                url_path="main",
            ),
            st.Page(
                render_leetcode_page,
                title="LeetCode Progress",
                icon=":material/code:",
                url_path="leetcode-progress",
            ),
            st.Page(
                render_ml_theory_page,
                title="ML Theory",
                icon=":material/menu_book:",
                url_path="ml-theory",
            ),
        ]
    )
    navigation.run()


def render_main_page() -> None:
    """Render the main dashboard page."""
    initialize_database()

    st.markdown(
        """
        <style>
        h1 {
            margin-top: -1rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.title("Main Page")
    st.write("A focused study dashboard for moving from Data Analyst to Data Scientist.")

    show_learning_dashboard()


def show_learning_dashboard() -> None:
    """Render today's study plan and weekly progress."""
    dashboard_data = get_dashboard_data()
    daily_df = dashboard_data["daily_progress"]
    weekly_df = dashboard_data["weekly_progress"]
    historical_df = dashboard_data["historical_progress"]

    st.header("Weekly Progress")

    overview_column, score_column = st.columns(2)
    overview_column.metric(
        "Weekly completion",
        f"{dashboard_data['weekly_completion_percent']:.1f}%",
    )
    score_column.metric(
        "Interview Readiness Score",
        f"{dashboard_data['readiness_score']:.1f} / 100",
    )

    st.progress(dashboard_data["weekly_completion_percent"] / 100)

    with st.container():
        check_updates_submitted = False
        activity_columns = st.columns(4)

        daily_values = daily_df.set_index("activity")["completed"].to_dict()

        for column, row in zip(activity_columns, weekly_df.to_dict("records")):
            with column:
                with st.container(border=True, height=340):
                    is_automatic_activity = row["activity"] in {"LeetCode", "ML Theory"}
                    st.subheader(row["activity"])
                    st.caption(
                        f"{row['completed']:g} / {row['target']:g} {row['unit']} this week"
                    )
                    st.progress(row["completion_percent"] / 100)
                    if row["activity"] == "LeetCode":
                        st.caption(f"Username: `{LEETCODE_USERNAME}`")
                        check_updates_submitted = st.button(
                            "Check for updates",
                            type="primary",
                            key="check_leetcode_updates_box",
                            use_container_width=True,
                        )
                    elif is_automatic_activity:
                        st.caption("Updated from the dedicated progress page.")
                    else:
                        st.number_input(
                            f"Today's completed {row['unit']}",
                            min_value=0.0,
                            value=float(daily_values.get(row["activity"], 0.0)),
                            step=0.5,
                            key=f"completed_{row['activity']}",
                        )

    if check_updates_submitted:
        check_leetcode_updates()

    progress_values = {
        "Lectures": float(st.session_state.get("completed_Lectures", 0.0)),
        "ML Project Practice": float(
            st.session_state.get("completed_ML Project Practice", 0.0)
        ),
    }

    st.markdown(
        """
        <style>
        div[data-testid="stHorizontalBlock"] {
            margin-top: -0.5rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    _, submit_column = st.columns([3, 1])
    with submit_column:
        submitted = st.button(
            "Save today's progress",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        update_today_progress(progress_values)
        st.success("Today's progress saved.")
        st.rerun()

    st.caption(
        f"Week of {dashboard_data['week_start']} through {dashboard_data['week_end']}"
    )

    weekly_chart_df = weekly_df.set_index("activity")[["completion_percent"]]
    st.bar_chart(weekly_chart_df)

    st.subheader("Historical progress")
    if historical_df.empty:
        st.info("No historical progress data available yet.")
    else:
        st.altair_chart(
            build_historical_progress_chart(historical_df),
            use_container_width=True,
        )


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
if __name__ == "__main__":
    main()
