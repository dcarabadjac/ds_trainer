import streamlit as st

from db.database import initialize_database
from app_services.ml_theory_service import (
    get_lecture_dashboard,
    mark_lecture_as_read,
)


def render_page() -> None:
    """Render the ML Theory page."""
    initialize_database()

    st.title("ML Theory")
    st.write("Track lecture-note reading progress for machine learning theory.")

    status_filter, topic_filter = show_filters()
    dashboard = get_lecture_dashboard(
        filter_status=status_filter,
        topic=topic_filter,
    )

    show_metrics(dashboard["stats"])
    show_lectures(dashboard["lectures"])


def main() -> None:
    """Run this page directly for local page-only debugging."""
    st.set_page_config(
        page_title="ML Theory | DS Interview Trainer",
        page_icon=":books:",
        layout="wide",
    )
    render_page()


def show_filters() -> tuple[str, str]:
    """Render page filters and return the selected values."""
    initial_dashboard = get_lecture_dashboard()

    status_column, topic_column = st.columns(2)
    status_filter = status_column.selectbox(
        "Status",
        ["show all", "unread only", "read only"],
    )
    topic_filter = topic_column.selectbox("Topic", initial_dashboard["topics"])

    return status_filter, topic_filter


def show_metrics(stats: dict) -> None:
    """Show ML Theory reading metrics."""
    total_column, read_column, remaining_column, completion_column = st.columns(4)

    total_column.metric("Total lectures", stats["total_lectures"])
    read_column.metric("Lectures read", stats["lectures_read"])
    remaining_column.metric("Lectures remaining", stats["lectures_remaining"])
    completion_column.metric("Completion", f"{stats['completion_percentage']:.1f}%")

    st.progress(stats["completion_percentage"] / 100)


def show_lectures(lectures_df) -> None:
    """Render lecture cards with links and read controls."""
    st.subheader("Lectures")

    if lectures_df.empty:
        st.info("No lectures match the selected filters.")
        return

    for lecture in lectures_df.to_dict("records"):
        with st.container(border=True):
            title = f"Lecture {lecture['lecture_number']}: {lecture['title']}"
            st.markdown(f"### {title}")

            detail_columns = st.columns([1, 1, 1, 1, 1])
            detail_columns[0].write(f"Topic: {lecture['topic']}")
            detail_columns[1].write(f"Source: {lecture['course']}")
            detail_columns[2].write(f"Status: {lecture['status']}")
            detail_columns[3].link_button("Source", lecture["source_url"])
            detail_columns[4].link_button("Open PDF", lecture["pdf_url"])

            button_disabled = lecture["status"] == "read"
            if st.button(
                "Mark as read",
                key=f"mark_read_{lecture['id']}",
                disabled=button_disabled,
            ):
                was_newly_marked = mark_lecture_as_read(lecture["id"])
                if was_newly_marked:
                    st.success("Lecture marked as read.")
                else:
                    st.info("This lecture was already marked as read.")
                st.rerun()


if __name__ == "__main__":
    main()
