import html
import os
import re
from contextlib import suppress
from typing import Any

import httpx
import pandas as pd
import streamlit as st

DEFAULT_API_URL = "https://job-tracker-api.onrender.com"
HTTP_TIMEOUT_SECONDS = 75.0
APPLICATION_STATUSES = ["saved", "applied", "interview", "offer", "rejected"]


def resolve_default_api_url() -> str:
    env_url = os.getenv("API_BASE_URL", "").strip()
    if env_url:
        return env_url.rstrip("/")

    with suppress(Exception):
        secret_url = str(st.secrets.get("API_BASE_URL", "")).strip()
        if secret_url:
            return secret_url.rstrip("/")

    return DEFAULT_API_URL


def clean_html_text(raw_html: str | None, max_length: int = 350) -> str:
    if not raw_html:
        return "No description provided."
    unescaped = html.unescape(raw_html)
    without_tags = re.sub(r"<[^>]+>", " ", unescaped)
    normalized = re.sub(r"\s+", " ", without_tags).strip()
    if len(normalized) <= max_length:
        return normalized
    return normalized[: max_length - 3].rstrip() + "..."


def api_request(
    method: str,
    base_url: str,
    path: str,
    *,
    token: str | None = None,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    form_data: dict[str, Any] | None = None,
) -> tuple[httpx.Response | None, str | None]:
    url = f"{base_url.rstrip('/')}{path}"
    headers: dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS) as client:
            response = client.request(
                method,
                url,
                headers=headers,
                params=params,
                json=json_body,
                data=form_data,
            )
        return response, None
    except httpx.TimeoutException:
        return (
            None,
            (
                "Request timed out. If the backend is hosted on Render Free tier, "
                "it may still be waking up from a cold start (up to 60-90s). Please retry."
            ),
        )
    except httpx.RequestError as exc:
        return None, f"Network error while contacting {url}: {exc}"


def extract_error_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
        if isinstance(payload, dict) and "detail" in payload:
            return str(payload["detail"])
    except ValueError:
        pass
    return response.text or f"HTTP {response.status_code}"


def render_sidebar() -> str:
    with st.sidebar:
        st.header("Connection & Auth")
        api_base_url = st.text_input(
            "API Base URL",
            value=resolve_default_api_url(),
            help="Backend URL (Render or local uvicorn).",
        ).strip().rstrip("/")

        token: str | None = st.session_state.get("access_token")
        user_email: str | None = st.session_state.get("user_email")

        if token:
            st.success(f"Signed in as {user_email or 'user'}")
            if st.button("Logout", use_container_width=True):
                st.session_state.pop("access_token", None)
                st.session_state.pop("user_email", None)
                st.rerun()

            st.divider()
            st.subheader("Sync Sources")
            col1, col2 = st.columns(2)
            for col, source_name in [(col1, "arbeitnow"), (col2, "jobicy")]:
                with col:
                    if st.button(f"Sync {source_name}", use_container_width=True):
                        with st.spinner(
                            f"Syncing {source_name} (cold start may take up to 60s)..."
                        ):
                            resp, err = api_request(
                                "POST",
                                api_base_url,
                                "/api/v1/sync/run",
                                token=token,
                                params={"source": source_name},
                            )
                        if err:
                            st.error(err)
                        elif resp is not None and resp.status_code == 200:
                            data = resp.json()
                            st.success(
                                f"{source_name}: +{data['inserted_count']} new, "
                                f"{data['updated_count']} updated"
                            )
                        elif resp is not None:
                            st.error(extract_error_detail(resp))
        else:
            auth_mode = st.radio("Account", ["Login", "Register"], horizontal=True)
            email = st.text_input("Email", key="auth_email")
            password = st.text_input("Password", type="password", key="auth_password")

            if auth_mode == "Login":
                if st.button("Login", use_container_width=True):
                    with st.spinner("Signing in..."):
                        resp, err = api_request(
                            "POST",
                            api_base_url,
                            "/api/v1/auth/login",
                            form_data={"username": email, "password": password},
                        )
                    if err:
                        st.error(err)
                    elif resp is not None and resp.status_code == 200:
                        st.session_state["access_token"] = resp.json()["access_token"]
                        st.session_state["user_email"] = email.strip().lower()
                        st.rerun()
                    elif resp is not None:
                        st.error(extract_error_detail(resp))
            else:
                if st.button("Register", use_container_width=True):
                    with st.spinner("Creating account..."):
                        resp, err = api_request(
                            "POST",
                            api_base_url,
                            "/api/v1/auth/register",
                            json_body={"email": email, "password": password},
                        )
                    if err:
                        st.error(err)
                    elif resp is not None and resp.status_code == 201:
                        st.success("Registered! Switch to Login to sign in.")
                    elif resp is not None:
                        st.error(extract_error_detail(resp))

    return api_base_url


def render_vacancy_card(
    vacancy: dict[str, Any],
    *,
    api_base_url: str,
    token: str | None,
    key_prefix: str,
) -> None:
    remote_badge = "Remote" if vacancy.get("is_remote") else "On-site"
    location = vacancy.get("location") or "Location not specified"
    tags = vacancy.get("tags") or []

    with st.container(border=True):
        top_col, action_col = st.columns([4, 1])
        with top_col:
            st.markdown(f"### [{vacancy['title']}]({vacancy['url']})")
            st.caption(
                f"{vacancy['company_name']} · {location} · {remote_badge} · "
                f"Source: `{vacancy['source']}` · ID: `{vacancy['id']}`"
            )
        with action_col:
            if token and st.button("Save", key=f"{key_prefix}_save_{vacancy['id']}"):
                resp, err = api_request(
                    "POST",
                    api_base_url,
                    "/api/v1/applications",
                    token=token,
                    json_body={"vacancy_id": vacancy["id"], "status": "saved"},
                )
                if err:
                    st.error(err)
                elif resp is not None and resp.status_code == 201:
                    st.success("Saved")
                elif resp is not None:
                    st.warning(extract_error_detail(resp))

        st.write(clean_html_text(vacancy.get("description")))
        if tags:
            st.caption("Tags: " + ", ".join(f"`{t}`" for t in tags[:10]))


def render_vacancies_tab(api_base_url: str, token: str | None) -> None:
    st.subheader("Browse Vacancies")

    col1, col2, col3, col4 = st.columns([3, 1.5, 1.5, 2])
    with col1:
        q = st.text_input("Search (q)", placeholder="e.g. python backend dev")
    with col2:
        source = st.selectbox("Source", ["All", "arbeitnow", "jobicy", "mock"])
    with col3:
        remote_choice = st.selectbox("Remote", ["All", "Remote only", "On-site only"])
    with col4:
        company = st.text_input("Company", placeholder="Company name")

    sort_col, limit_col, page_col = st.columns([2, 1, 1])
    with sort_col:
        sort_by = st.selectbox("Sort by", ["newest", "oldest", "title"])
    with limit_col:
        limit = st.selectbox("Per page", [10, 20, 50], index=0)
    with page_col:
        page = st.number_input("Page", min_value=1, value=1, step=1)

    params: dict[str, Any] = {
        "sort": sort_by,
        "limit": limit,
        "offset": (int(page) - 1) * int(limit),
    }
    if q.strip():
        params["q"] = q.strip()
    if source != "All":
        params["source"] = source
    if remote_choice == "Remote only":
        params["remote"] = "true"
    elif remote_choice == "On-site only":
        params["remote"] = "false"
    if company.strip():
        params["company"] = company.strip()

    with st.spinner("Loading vacancies..."):
        resp, err = api_request("GET", api_base_url, "/api/v1/vacancies", params=params)

    if err:
        st.error(err)
        return
    if resp is None or resp.status_code != 200:
        if resp is not None:
            st.error(extract_error_detail(resp))
        return

    payload = resp.json()
    items = payload.get("items", [])
    total = payload.get("total", 0)
    st.caption(f"Showing {len(items)} of {total} matching vacancies")

    if not items:
        st.info("No vacancies matched your filters.")
        return

    for vacancy in items:
        render_vacancy_card(
            vacancy,
            api_base_url=api_base_url,
            token=token,
            key_prefix="browse",
        )


def render_analytics_tab(api_base_url: str) -> None:
    st.subheader("Market Analytics")
    days = st.slider("Daily window (days)", min_value=1, max_value=90, value=30)

    with st.spinner("Loading analytics..."):
        sum_resp, sum_err = api_request(
            "GET",
            api_base_url,
            "/api/v1/analytics/summary",
            params={"days": days},
        )
        tags_resp, tags_err = api_request(
            "GET",
            api_base_url,
            "/api/v1/analytics/top-tags",
            params={"limit": 15},
        )

    if sum_err:
        st.error(sum_err)
        return
    if sum_resp is None or sum_resp.status_code != 200:
        if sum_resp is not None:
            st.error(extract_error_detail(sum_resp))
        return

    summary = sum_resp.json()
    m1, m2, m3 = st.columns(3)
    m1.metric("Total Vacancies", summary["total_vacancies"])
    m2.metric("Remote Vacancies", summary["remote_count"])
    m3.metric("Remote Ratio", f"{round(summary['remote_ratio'] * 100)}%")

    left, right = st.columns(2)
    with left:
        st.markdown("#### By Source")
        by_source = summary.get("by_source", [])
        if by_source:
            st.dataframe(pd.DataFrame(by_source), use_container_width=True, hide_index=True)
        else:
            st.info("No source data yet.")

    with right:
        st.markdown("#### Top Tags")
        if tags_err:
            st.error(tags_err)
        elif tags_resp is not None and tags_resp.status_code == 200:
            top_tags = tags_resp.json().get("tags", [])
            if top_tags:
                df_tags = pd.DataFrame(top_tags).set_index("tag")
                st.bar_chart(df_tags)
            else:
                st.info("No tags yet.")
        elif tags_resp is not None:
            st.error(extract_error_detail(tags_resp))

    daily = summary.get("daily_published", [])
    if daily:
        st.markdown("#### Daily Published")
        df_daily = pd.DataFrame(daily).set_index("date")
        st.bar_chart(df_daily)


def render_profiles_and_tracker_tab(api_base_url: str, token: str | None) -> None:
    if not token:
        st.info("Please log in via the sidebar to manage search profiles and track applications.")
        return

    prof_col, app_col = st.columns(2)

    with prof_col:
        st.subheader("Search Profiles")
        with st.form("create_profile_form"):
            name = st.text_input("Profile name", placeholder="Python Backend Remote")
            keywords_raw = st.text_input("Keywords (comma-separated)", placeholder="python, fastapi")
            remote_only = st.checkbox("Remote only", value=True)
            notify_tg = st.checkbox("Notify via Telegram", value=False)
            submitted = st.form_submit_button("Create Profile")

            if submitted:
                keywords = [k.strip() for k in keywords_raw.split(",") if k.strip()]
                resp, err = api_request(
                    "POST",
                    api_base_url,
                    "/api/v1/profiles",
                    token=token,
                    json_body={
                        "name": name,
                        "keywords": keywords,
                        "remote_only": remote_only,
                        "notify_telegram": notify_tg,
                    },
                )
                if err:
                    st.error(err)
                elif resp is not None and resp.status_code == 201:
                    st.success("Profile created!")
                    st.rerun()
                elif resp is not None:
                    st.error(extract_error_detail(resp))

        prof_resp, prof_err = api_request("GET", api_base_url, "/api/v1/profiles", token=token)
        if prof_err:
            st.error(prof_err)
        elif prof_resp is not None and prof_resp.status_code == 200:
            profiles = prof_resp.json()
            if not profiles:
                st.info("No search profiles yet.")
            for prof in profiles:
                with st.container(border=True):
                    st.markdown(f"**{prof['name']}**")
                    st.caption(
                        f"Keywords: {', '.join(prof['keywords']) or 'any'} | "
                        f"Remote only: {prof['remote_only']}"
                    )
                    b1, b2 = st.columns(2)
                    with b1:
                        if st.button("Matches", key=f"match_{prof['id']}"):
                            st.session_state["selected_profile_id"] = prof["id"]
                    with b2:
                        if st.button("Delete", key=f"del_prof_{prof['id']}"):
                            del_resp, del_err = api_request(
                                "DELETE",
                                api_base_url,
                                f"/api/v1/profiles/{prof['id']}",
                                token=token,
                            )
                            if del_err:
                                st.error(del_err)
                            elif del_resp is not None and del_resp.status_code == 204:
                                st.rerun()

            selected_id = st.session_state.get("selected_profile_id")
            if selected_id is not None:
                m_resp, m_err = api_request(
                    "GET",
                    api_base_url,
                    f"/api/v1/profiles/{selected_id}/matches",
                    token=token,
                    params={"limit": 10},
                )
                if m_err:
                    st.error(m_err)
                elif m_resp is not None and m_resp.status_code == 200:
                    matches = m_resp.json().get("items", [])
                    st.markdown(f"#### Matches for profile #{selected_id} ({len(matches)})")
                    for v in matches:
                        render_vacancy_card(
                            v,
                            api_base_url=api_base_url,
                            token=token,
                            key_prefix=f"prof_{selected_id}",
                        )

    with app_col:
        st.subheader("Application Tracker")
        with st.form("create_app_form"):
            vacancy_id = st.number_input("Vacancy ID", min_value=1, step=1)
            app_status = st.selectbox("Status", APPLICATION_STATUSES)
            notes = st.text_area("Notes", placeholder="Optional notes")
            app_submitted = st.form_submit_button("Add Application")

            if app_submitted:
                resp, err = api_request(
                    "POST",
                    api_base_url,
                    "/api/v1/applications",
                    token=token,
                    json_body={
                        "vacancy_id": int(vacancy_id),
                        "status": app_status,
                        "notes": notes or None,
                    },
                )
                if err:
                    st.error(err)
                elif resp is not None and resp.status_code == 201:
                    st.success("Application added!")
                    st.rerun()
                elif resp is not None:
                    st.error(extract_error_detail(resp))

        status_filter = st.selectbox("Filter status", ["All", *APPLICATION_STATUSES])
        app_params = {"status": status_filter} if status_filter != "All" else None
        apps_resp, apps_err = api_request(
            "GET",
            api_base_url,
            "/api/v1/applications",
            token=token,
            params=app_params,
        )
        if apps_err:
            st.error(apps_err)
        elif apps_resp is not None and apps_resp.status_code == 200:
            apps = apps_resp.json()
            if not apps:
                st.info("No tracked applications yet.")
            for item in apps:
                vac = item.get("vacancy") or {}
                title = vac.get("title", f"Vacancy #{item['vacancy_id']}")
                company_name = vac.get("company_name", "")
                with st.container(border=True):
                    st.markdown(f"**{title}** — {company_name}")
                    if item.get("notes"):
                        st.caption(f"Notes: {item['notes']}")

                    current_idx = (
                        APPLICATION_STATUSES.index(item["status"])
                        if item["status"] in APPLICATION_STATUSES
                        else 0
                    )
                    new_status = st.selectbox(
                        "Status",
                        APPLICATION_STATUSES,
                        index=current_idx,
                        key=f"status_{item['id']}",
                    )
                    c1, c2 = st.columns(2)
                    with c1:
                        if st.button("Update", key=f"upd_app_{item['id']}"):
                            upd_resp, upd_err = api_request(
                                "PATCH",
                                api_base_url,
                                f"/api/v1/applications/{item['id']}",
                                token=token,
                                json_body={"status": new_status},
                            )
                            if upd_err:
                                st.error(upd_err)
                            elif upd_resp is not None and upd_resp.status_code == 200:
                                st.rerun()
                    with c2:
                        if st.button("Delete", key=f"del_app_{item['id']}"):
                            del_resp, del_err = api_request(
                                "DELETE",
                                api_base_url,
                                f"/api/v1/applications/{item['id']}",
                                token=token,
                            )
                            if del_err:
                                st.error(del_err)
                            elif del_resp is not None and del_resp.status_code == 204:
                                st.rerun()


def main() -> None:
    st.set_page_config(page_title="Job & Internship Tracker", layout="wide")
    st.title("Job & Internship Tracker")

    api_base_url = render_sidebar()
    token: str | None = st.session_state.get("access_token")

    tab_vacancies, tab_analytics, tab_profiles = st.tabs(
        ["Vacancies", "Analytics", "Profiles & Tracker"]
    )
    with tab_vacancies:
        render_vacancies_tab(api_base_url, token)
    with tab_analytics:
        render_analytics_tab(api_base_url)
    with tab_profiles:
        render_profiles_and_tracker_tab(api_base_url, token)


if __name__ == "__main__":
    main()
