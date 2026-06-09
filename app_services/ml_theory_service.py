import pandas as pd

from db.database import (
    get_ml_lectures_with_progress,
    insert_ml_lectures,
    mark_ml_lecture_read,
)


ACTIVE_COURSE = "ml1-2026-spring"
APPENDED_COURSE = "2025-spring"


def create_lecture(
    course: str,
    file_name: str,
    lecture_number: int,
    title: str,
    topic: str,
) -> dict:
    """Create one lecture entry with GitHub source and raw PDF URLs."""
    base_path = f"{course}/lecture-notes/{file_name}"

    return {
        "id": f"{course}-{file_name.removesuffix('.pdf')}",
        "course": course,
        "lecture_number": lecture_number,
        "title": title,
        "topic": topic,
        "pdf_url": (
            "https://raw.githubusercontent.com/esokolov/ml-course-hse/master/"
            f"{base_path}"
        ),
        "source_url": (
            "https://github.com/esokolov/ml-course-hse/blob/master/"
            f"{base_path}"
        ),
    }


DEFAULT_LECTURES = [
    create_lecture(
        ACTIVE_COURSE,
        "lecture01-intro.pdf",
        1,
        "Introduction to Machine Learning",
        "ML overview",
    ),
    create_lecture(
        ACTIVE_COURSE,
        "lecture02-linregr.pdf",
        2,
        "Linear Regression I",
        "Linear models",
    ),
    create_lecture(
        ACTIVE_COURSE,
        "lecture03-linregr.pdf",
        3,
        "Linear Regression II",
        "Linear models",
    ),
    create_lecture(
        ACTIVE_COURSE,
        "lecture04-linclass.pdf",
        4,
        "Linear Classification I",
        "Classification",
    ),
    create_lecture(
        ACTIVE_COURSE,
        "lecture05-linclass.pdf",
        5,
        "Linear Classification II",
        "Classification",
    ),
    create_lecture(
        ACTIVE_COURSE,
        "lecture06-linclass.pdf",
        6,
        "Linear Classification III",
        "Classification",
    ),
    create_lecture(
        ACTIVE_COURSE,
        "lecture07-deeplearning.pdf",
        7,
        "Deep Learning",
        "Neural networks",
    ),
    create_lecture(
        ACTIVE_COURSE,
        "lecture09-trees.pdf",
        9,
        "Decision Trees",
        "Trees",
    ),
    create_lecture(
        ACTIVE_COURSE,
        "lecture10-ensembles.pdf",
        10,
        "Ensembles I",
        "Ensembles",
    ),
    create_lecture(
        ACTIVE_COURSE,
        "lecture11-ensembles.pdf",
        11,
        "Ensembles II",
        "Ensembles",
    ),
    create_lecture(
        ACTIVE_COURSE,
        "lecture12-ensembles.pdf",
        12,
        "Ensembles III",
        "Ensembles",
    ),
    create_lecture(
        APPENDED_COURSE,
        "lecture13-kernels.pdf",
        13,
        "Kernels I",
        "Kernels",
    ),
    create_lecture(
        APPENDED_COURSE,
        "lecture14-kernels.pdf",
        14,
        "Kernels II",
        "Kernels",
    ),
    create_lecture(
        APPENDED_COURSE,
        "lecture15-em.pdf",
        15,
        "Expectation-Maximization",
        "EM algorithm",
    ),
    create_lecture(
        APPENDED_COURSE,
        "lecture16-anomaly.pdf",
        16,
        "Anomaly Detection",
        "Anomaly detection",
    ),
    create_lecture(
        APPENDED_COURSE,
        "lecture17-clusterization.pdf",
        17,
        "Clusterization",
        "Clustering",
    ),
    create_lecture(
        APPENDED_COURSE,
        "lecture18-knn.pdf",
        18,
        "K Nearest Neighbors",
        "Nearest neighbors",
    ),
]


def ensure_default_lectures() -> None:
    """Insert missing default lectures while keeping existing progress."""
    insert_ml_lectures(DEFAULT_LECTURES)


def get_lecture_dashboard(filter_status: str = "show all", topic: str = "All") -> dict:
    """Return lecture rows, topics, and progress stats for the ML Theory page."""
    ensure_default_lectures()

    lectures_df = pd.DataFrame(get_ml_lectures_with_progress())
    if lectures_df.empty:
        lectures_df = pd.DataFrame(
            columns=[
                "id",
                "course",
                "lecture_number",
                "title",
                "topic",
                "pdf_url",
                "source_url",
                "status",
                "marked_read_at",
            ]
        )

    stats = calculate_stats(lectures_df)
    filtered_df = filter_lectures(
        lectures_df=lectures_df,
        filter_status=filter_status,
        topic=topic,
    )

    topics = ["All"] + sorted(lectures_df["topic"].dropna().unique().tolist())

    return {
        "lectures": filtered_df,
        "topics": topics,
        "stats": stats,
    }


def mark_lecture_as_read(lecture_id: str) -> bool:
    """Mark a lecture as read without double-counting."""
    return mark_ml_lecture_read(lecture_id)


def calculate_stats(lectures_df: pd.DataFrame) -> dict:
    """Calculate ML Theory completion stats."""
    total_lectures = len(lectures_df)
    lectures_read = int((lectures_df["status"] == "read").sum())
    lectures_remaining = total_lectures - lectures_read

    if total_lectures == 0:
        completion_percentage = 0.0
    else:
        completion_percentage = round(lectures_read / total_lectures * 100, 1)

    return {
        "total_lectures": total_lectures,
        "lectures_read": lectures_read,
        "lectures_remaining": lectures_remaining,
        "completion_percentage": completion_percentage,
    }


def filter_lectures(
    lectures_df: pd.DataFrame,
    filter_status: str,
    topic: str,
) -> pd.DataFrame:
    """Apply status and topic filters to the lecture list."""
    filtered_df = lectures_df.copy()

    if filter_status == "unread only":
        filtered_df = filtered_df[filtered_df["status"] == "unread"]
    elif filter_status == "read only":
        filtered_df = filtered_df[filtered_df["status"] == "read"]

    if topic != "All":
        filtered_df = filtered_df[filtered_df["topic"] == topic]

    return filtered_df.sort_values("lecture_number").reset_index(drop=True)
