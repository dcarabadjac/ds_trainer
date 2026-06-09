import json
from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd

from db.database import (
    ensure_default_daily_plan,
    ensure_default_weekly_goals,
    get_daily_plan,
    get_daily_progress,
    get_daily_progress_between,
    get_latest_leetcode_snapshot_before,
    get_leetcode_snapshots_between,
    get_ml_theory_completed_between,
    get_weekly_goals,
    save_daily_progress,
)


ACTIVITY_UNITS = {
    "Lectures": "hours",
    "LeetCode": "problems",
    "ML Theory": "chapters",
    "ML Project Practice": "hours",
}

ACTIVITY_ORDER = [
    "Lectures",
    "LeetCode",
    "ML Theory",
    "ML Project Practice",
]


def get_dashboard_data(today: date | None = None) -> dict[str, Any]:
    """Return all data needed by the learning dashboard."""
    today = today or date.today()
    today_text = today.isoformat()
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)

    ensure_default_daily_plan(today_text)
    ensure_default_weekly_goals(week_start.isoformat())

    daily_df = build_daily_progress(today_text)
    weekly_df = build_weekly_progress(week_start, week_end)
    burnup_df = build_leetcode_burnup(week_start, week_end)

    return {
        "today": today_text,
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "daily_progress": daily_df,
        "weekly_progress": weekly_df,
        "leetcode_burnup": burnup_df,
        "daily_completion_percent": calculate_average_completion(daily_df),
        "weekly_completion_percent": calculate_average_completion(weekly_df),
        "readiness_score": calculate_interview_readiness_score(weekly_df),
    }


def update_today_progress(progress_values: dict[str, float], today: date | None = None) -> None:
    """Save completed progress values for today."""
    today = today or date.today()
    today_text = today.isoformat()

    for activity, completed in progress_values.items():
        save_daily_progress(
            date=today_text,
            activity=activity,
            completed=float(completed),
        )


def build_daily_progress(today_text: str) -> pd.DataFrame:
    """Combine today's plan and saved progress into one table."""
    plan_df = pd.DataFrame(get_daily_plan(today_text))
    progress_df = pd.DataFrame(get_daily_progress(today_text))

    if progress_df.empty:
        progress_df = pd.DataFrame(columns=["activity", "completed"])

    daily_df = plan_df.merge(
        progress_df[["activity", "completed"]],
        on="activity",
        how="left",
    )
    daily_df["completed"] = daily_df["completed"].fillna(0.0)
    daily_df = apply_automatic_daily_progress(daily_df, today_text)
    daily_df["unit"] = daily_df["activity"].map(ACTIVITY_UNITS)
    daily_df["completion_percent"] = (
        daily_df["completed"] / daily_df["target"] * 100
    ).clip(upper=100)

    return sort_by_activity_order(daily_df)


def build_weekly_progress(week_start: date, week_end: date) -> pd.DataFrame:
    """Calculate weekly completed amount and completion percent by activity."""
    goals_df = pd.DataFrame(get_weekly_goals(week_start.isoformat()))
    progress_df = pd.DataFrame(
        get_daily_progress_between(week_start.isoformat(), week_end.isoformat())
    )

    if progress_df.empty:
        completed_df = pd.DataFrame(columns=["activity", "completed"])
    else:
        completed_df = (
            progress_df.groupby("activity", as_index=False)["completed"].sum()
        )

    weekly_df = goals_df.merge(completed_df, on="activity", how="left")
    weekly_df["completed"] = weekly_df["completed"].fillna(0.0)
    weekly_df = apply_automatic_weekly_progress(weekly_df, week_start, week_end)
    weekly_df["unit"] = weekly_df["activity"].map(ACTIVITY_UNITS)
    weekly_df["completion_percent"] = (
        weekly_df["completed"] / weekly_df["target"] * 100
    ).clip(upper=100)

    return sort_by_activity_order(weekly_df)


def build_leetcode_burnup(week_start: date, week_end: date) -> pd.DataFrame:
    """Build target and actual cumulative LeetCode progress for the week."""
    goals_df = pd.DataFrame(get_weekly_goals(week_start.isoformat()))

    leetcode_goal = goals_df.loc[
        goals_df["activity"] == "LeetCode",
        "target",
    ].sum()

    days = pd.date_range(week_start, week_end, freq="D")
    burnup_df = pd.DataFrame({"date": days})
    burnup_df["target cumulative"] = [
        round((index + 1) * leetcode_goal / len(days), 2)
        for index in range(len(days))
    ]
    burnup_df["actual cumulative"] = get_leetcode_daily_progress(
        week_start,
        week_end,
    ).reindex(days, fill_value=0.0).cumsum().values

    return burnup_df[["date", "target cumulative", "actual cumulative"]]


def apply_automatic_daily_progress(
    daily_df: pd.DataFrame,
    today_text: str,
) -> pd.DataFrame:
    """Replace manual values with automatic progress where possible."""
    daily_df = daily_df.copy()

    ml_theory_count = get_ml_theory_count_for_day(today_text)
    daily_df.loc[daily_df["activity"] == "ML Theory", "completed"] = ml_theory_count

    leetcode_count = get_leetcode_daily_progress_for_date(today_text)
    if leetcode_count is not None:
        daily_df.loc[daily_df["activity"] == "LeetCode", "completed"] = leetcode_count

    return daily_df


def apply_automatic_weekly_progress(
    weekly_df: pd.DataFrame,
    week_start: date,
    week_end: date,
) -> pd.DataFrame:
    """Replace weekly manual values with automatic progress where possible."""
    weekly_df = weekly_df.copy()

    ml_theory_total = get_ml_theory_weekly_count(week_start, week_end)
    weekly_df.loc[weekly_df["activity"] == "ML Theory", "completed"] = ml_theory_total

    leetcode_total = get_leetcode_daily_progress(week_start, week_end).sum()
    weekly_df.loc[weekly_df["activity"] == "LeetCode", "completed"] = leetcode_total

    return weekly_df


def get_ml_theory_count_for_day(day_text: str) -> float:
    """Return the number of lectures marked read on one day."""
    rows = get_ml_theory_completed_between(day_text, day_text)
    if not rows:
        return 0.0

    return float(rows[0]["completed"])


def get_ml_theory_weekly_count(week_start: date, week_end: date) -> float:
    """Return lectures marked read during the current week."""
    rows = get_ml_theory_completed_between(
        week_start.isoformat(),
        week_end.isoformat(),
    )
    return float(sum(row["completed"] for row in rows))


def get_leetcode_daily_progress_for_date(day_text: str) -> float | None:
    """Return LeetCode solved count for one day when snapshots are available."""
    day = date.fromisoformat(day_text)
    daily_progress = get_leetcode_daily_progress(day, day)

    if daily_progress.empty:
        return None

    return float(daily_progress.iloc[0])


def get_leetcode_daily_progress(week_start: date, week_end: date) -> pd.Series:
    """Estimate daily LeetCode solved problems from saved API snapshots."""
    snapshots_df = pd.DataFrame(
        get_leetcode_snapshots_between(week_start.isoformat(), week_end.isoformat())
    )
    days = pd.date_range(week_start, week_end, freq="D")

    if snapshots_df.empty:
        return pd.Series(0.0, index=days)

    snapshots_df["date"] = pd.to_datetime(snapshots_df["date"])
    baseline_total = get_leetcode_baseline_total(week_start)
    if baseline_total is None:
        return get_leetcode_progress_from_accepted_submissions(snapshots_df, days)

    daily_totals = (
        snapshots_df.groupby("date", as_index=False)["total_solved"].max()
    ).sort_values("date")
    daily_totals["previous_total"] = daily_totals["total_solved"].shift(1)
    daily_totals["previous_total"] = daily_totals["previous_total"].fillna(
        baseline_total
    )
    daily_totals["completed"] = (
        daily_totals["total_solved"] - daily_totals["previous_total"]
    )
    daily_totals["completed"] = daily_totals["completed"].clip(lower=0)

    progress = daily_totals.set_index("date")["completed"]
    return progress.reindex(days, fill_value=0.0)


def get_leetcode_baseline_total(start_date: date) -> float | None:
    """Return the latest total solved count before a date range starts."""
    snapshot = get_latest_leetcode_snapshot_before(start_date.isoformat())
    if snapshot is None:
        return None

    return float(snapshot["total_solved"])


def get_leetcode_progress_from_accepted_submissions(
    snapshots_df: pd.DataFrame,
    days: pd.DatetimeIndex,
) -> pd.Series:
    """Count accepted submissions from snapshot data when no baseline exists."""
    solved_by_day = {day: set() for day in days}

    for snapshot_json in snapshots_df["snapshot_json"].dropna():
        try:
            snapshot = json.loads(snapshot_json)
        except json.JSONDecodeError:
            continue

        accepted_submissions = extract_submission_rows(
            snapshot.get("accepted_submissions", {})
        )

        for submission in accepted_submissions:
            solved_date = get_submission_date(submission)
            problem_id = submission.get("titleSlug") or submission.get("title")

            if solved_date is None or problem_id is None:
                continue

            solved_day = pd.Timestamp(solved_date)
            if solved_day in solved_by_day:
                solved_by_day[solved_day].add(problem_id)

    return pd.Series(
        [float(len(solved_by_day[day])) for day in days],
        index=days,
    )


def extract_submission_rows(data: dict) -> list[dict]:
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


def get_submission_date(submission: dict) -> date | None:
    """Return the calendar date for a LeetCode submission row."""
    timestamp = submission.get("timestamp")
    if timestamp is None:
        return None

    try:
        return datetime.fromtimestamp(int(timestamp)).date()
    except (TypeError, ValueError):
        return None


def calculate_average_completion(daily_df: pd.DataFrame) -> float:
    """Return the average completion percentage for today's activities."""
    if daily_df.empty:
        return 0.0

    return round(float(daily_df["completion_percent"].mean()), 1)


def calculate_interview_readiness_score(daily_df: pd.DataFrame) -> float:
    """Calculate the simple 0 to 100 interview readiness score."""
    if daily_df.empty:
        return 0.0

    activity_scores = daily_df.set_index("activity")["completion_percent"]
    score = (
        0.25 * activity_scores.get("LeetCode", 0.0)
        + 0.25 * activity_scores.get("ML Theory", 0.0)
        + 0.25 * activity_scores.get("ML Project Practice", 0.0)
        + 0.25 * activity_scores.get("Lectures", 0.0)
    )

    return round(float(score), 1)


def sort_by_activity_order(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Sort rows in the dashboard's preferred activity order."""
    dataframe = dataframe.copy()
    dataframe["activity_order"] = dataframe["activity"].apply(
        lambda activity: (
            ACTIVITY_ORDER.index(activity)
            if activity in ACTIVITY_ORDER
            else len(ACTIVITY_ORDER)
        )
    )
    dataframe = dataframe.sort_values("activity_order")
    return dataframe.drop(columns=["activity_order"]).reset_index(drop=True)
