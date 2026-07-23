"""Streamlit dashboard — view collector stats & browse collected jobs.

Run:
    streamlit run dashboard.py
    # or: python -m streamlit run dashboard.py

Then open http://localhost:8501 in your browser.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine

DB_PATH = Path(__file__).parent / "data" / "jobs.db"


@st.cache_resource
def get_engine():
    if not DB_PATH.exists():
        st.error(f"DB not found at {DB_PATH}. Run `python -m collector.cli db upgrade` first.")
        st.stop()
    return create_engine(f"sqlite:///{DB_PATH}")


@st.cache_data(ttl=30)
def load_overview():
    e = get_engine()
    df = pd.read_sql_query(
        """
        SELECT
          (SELECT COUNT(*) FROM company WHERE enabled = 1) AS enabled_companies,
          (SELECT COUNT(*) FROM company) AS total_companies,
          (SELECT COUNT(*) FROM job_posting WHERE removed_at IS NULL) AS active_jobs,
          (SELECT COUNT(*) FROM job_posting) AS all_jobs,
          (SELECT COUNT(*) FROM job_posting WHERE removed_at IS NOT NULL) AS removed_jobs,
          (SELECT COUNT(DISTINCT company_id) FROM job_posting) AS companies_with_data,
          (SELECT COUNT(*) FROM collection_run) AS total_runs
        """,
        e,
    )
    return df.iloc[0]


@st.cache_data(ttl=30)
def load_per_company():
    e = get_engine()
    return pd.read_sql_query(
        """
        SELECT c.name AS company, c.adapter_type, c.category AS company_category,
               COUNT(j.id) AS active_jobs
        FROM company c
        LEFT JOIN job_posting j ON j.company_id = c.id AND j.removed_at IS NULL
        GROUP BY c.id
        HAVING active_jobs > 0
        ORDER BY active_jobs DESC
        """,
        e,
    )


@st.cache_data(ttl=30)
def load_probes():
    e = get_engine()
    return pd.read_sql_query(
        """
        SELECT p.id, p.company_id, c.name AS company, p.probed_at,
               p.careers_url_checked, p.ats_detected, p.api_accessible,
               p.job_count_estimate, p.beijing_sde_estimate,
               p.value_score, p.cost_score, p.recommendation, p.skip_reason, p.notes
        FROM probe_result p
        JOIN company c ON c.id = p.company_id
        ORDER BY p.probed_at DESC
        """,
        e,
    )


@st.cache_data(ttl=30)
def load_jobs():
    e = get_engine()
    return pd.read_sql_query(
        """
        SELECT j.id, j.title, j.department, j.location, j.job_category,
               j.recruitment_type, j.employment_type, j.experience,
               j.published_at, j.published_at_source,
               j.first_seen_at, j.last_seen_at, j.removed_at, j.url,
               c.name AS company, c.adapter_type, c.category AS company_category
        FROM job_posting j
        JOIN company c ON c.id = j.company_id
        """,
        e,
    )


def main():
    st.set_page_config(page_title="Job Collector Dashboard", page_icon="📊", layout="wide")
    st.title("📊 Job Posting Collector")

    # --- Overview metrics ---
    overview = load_overview()
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("在册岗位", f"{overview['active_jobs']:,}")
    col2.metric("有数据公司", f"{overview['companies_with_data']}")
    col3.metric("启用公司", f"{overview['enabled_companies']}/{overview['total_companies']}")
    col4.metric("已下线岗位", f"{overview['removed_jobs']:,}")
    col5.metric("抓取次数", f"{overview['total_runs']}")

    st.divider()

    # --- Probe status (triage table) ---
    st.subheader("Probe 决策记录")
    probe_df = load_probes()
    if not probe_df.empty:
        # Latest probe per company
        latest = probe_df.sort_values("probed_at", ascending=False).drop_duplicates("company_id")
        rec_counts = latest["recommendation"].value_counts()
        p1, p2, p3 = st.columns([1, 2, 2])
        with p1:
            st.metric("已 Probe 公司", f"{len(latest)}")
        with p2:
            cols = st.columns(3)
            for i, rec in enumerate(["do", "maybe", "skip"]):
                cols[i].metric(rec.upper(), rec_counts.get(rec, 0))
        with p3:
            st.dataframe(
                latest[["company", "ats_detected", "value_score", "cost_score", "recommendation", "skip_reason"]]
                .sort_values(["recommendation", "value_score"], ascending=[True, False]),
                width="stretch",
                hide_index=True,
            )
    else:
        st.info("还没 probe 数据。跑 `collector probe-pending --limit 10` 评估未配置的公司。")

    st.divider()

    # --- Per-company distribution ---
    st.subheader("按公司分布")
    per_co = load_per_company()
    if per_co.empty:
        st.info("还没有数据。先跑 `collector run --company X` 抓一些岗位。")
        return

    left, right = st.columns([1, 2])
    with left:
        st.dataframe(
            per_co[["company", "adapter_type", "active_jobs"]],
            width="stretch",
            hide_index=True,
        )
    with right:
        st.bar_chart(per_co.set_index("company")["active_jobs"])

    st.divider()

    # --- Load all jobs for further analysis ---
    jobs = load_jobs()

    # --- job_category distribution ---
    st.subheader("按类别分布")
    active = jobs[jobs["removed_at"].isna()].copy()
    cat_counts = (
        active["job_category"].fillna("(未分类)").value_counts().rename_axis("category").reset_index(name="count")
    )
    c1, c2 = st.columns([2, 1])
    with c1:
        st.bar_chart(cat_counts.set_index("category")["count"])
    with c2:
        st.dataframe(cat_counts, width="stretch", hide_index=True)

    # --- published_at_source (data quality) ---
    st.subheader("发布日期来源（数据质量指标）")
    src_df = (
        active["published_at_source"].fillna("(none)").value_counts()
        .rename_axis("source").reset_index(name="count")
    )
    total = src_df["count"].sum()
    src_df["proportion"] = (src_df["count"] / total * 100).round(1).astype(str) + "%"
    s1, s2 = st.columns([2, 1])
    with s1:
        st.bar_chart(src_df.set_index("source")["count"])
    with s2:
        st.dataframe(src_df, width="stretch", hide_index=True)

    # --- recruitment_type split ---
    rt_col1, rt_col2 = st.columns(2)
    with rt_col1:
        st.subheader("招聘类型分布")
        rt_counts = active["recruitment_type"].fillna("social (默认)").value_counts()
        st.bar_chart(rt_counts)

    with rt_col2:
        st.subheader("公司类别分布")
        cc_counts = active["company_category"].fillna("(未分类)").value_counts()
        st.bar_chart(cc_counts)

    st.divider()

    # --- Time trend ---
    st.subheader("近 30 天新增趋势")
    active["first_seen_day"] = pd.to_datetime(active["first_seen_at"]).dt.date
    trend = active.groupby("first_seen_day").size().rename("new_jobs")
    if not trend.empty:
        all_days = pd.date_range(
            end=date.today(), periods=30, freq="D"
        ).date
        trend = trend.reindex(all_days, fill_value=0)
        st.line_chart(trend)
    else:
        st.info("无 first_seen_at 数据。")

    st.divider()

    # --- Filterable job table ---
    st.subheader("岗位列表（可筛选）")
    with st.expander("筛选条件", expanded=True):
        fcol1, fcol2, fcol3, fcol4 = st.columns(4)
        with fcol1:
            company_filter = st.multiselect(
                "公司", sorted(jobs["company"].unique())
            )
        with fcol2:
            category_filter = st.multiselect(
                "类别", sorted(jobs["job_category"].dropna().unique())
            )
        with fcol3:
            city_filter = st.multiselect(
                "城市", sorted(jobs["location"].dropna().unique())
            )
        with fcol4:
            only_active = st.checkbox("只看在册岗位", value=True)

    filtered = jobs.copy()
    if only_active:
        filtered = filtered[filtered["removed_at"].isna()]
    if company_filter:
        filtered = filtered[filtered["company"].isin(company_filter)]
    if category_filter:
        filtered = filtered[filtered["job_category"].isin(category_filter)]
    if city_filter:
        mask = filtered["location"].apply(
            lambda x: any(c in (x or "") for c in city_filter)
        )
        filtered = filtered[mask]

    st.caption(f"显示 {len(filtered)} 条岗位")
    st.dataframe(
        filtered[
            [
                "company", "title", "location", "job_category",
                "published_at", "published_at_source", "url",
            ]
        ],
        width="stretch",
        hide_index=True,
        column_config={
            "url": st.column_config.LinkColumn("url", display_text="打开"),
        },
    )

    # --- Footer ---
    st.divider()
    st.caption(
        f"数据源: `{DB_PATH}`  |  "
        f"最近更新: {datetime.now().strftime('%Y-%m-%d %H:%M')}  |  "
        f"运行 `python -m collector.cli run --all` 刷新数据"
    )


main()
