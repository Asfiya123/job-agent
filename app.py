# import os

# import streamlit as st

# from agent import JobAgent
# from tools import tracker

# st.set_page_config(page_title="Job Application Agent", page_icon="💼", layout="wide")

# os.makedirs("data", exist_ok=True)
# RESUME_PATH = "data/resume.pdf"
# JOB_PATH = "data/job.txt"


# def write_if_changed(path, content):
#     """Write a file only if the content changed, so cached parsing stays valid."""
#     data = content if isinstance(content, bytes) else content.encode("utf-8")
#     if os.path.exists(path):
#         with open(path, "rb") as f:
#             if f.read() == data:
#                 return
#     with open(path, "wb") as f:
#         f.write(data)


# def decline_in_chat(message):
#     """In chat, saving needs the buttons in the other tabs, so decline here."""
#     return False


# # ---------- session state ----------
# if "tool_log" not in st.session_state:
#     st.session_state.tool_log = []
#     st.session_state.messages = []
#     st.session_state.saved_current = False
#     st.session_state.agent = JobAgent(approve=decline_in_chat, log=lambda *a, **k: None)
#     st.session_state.chat_agent = JobAgent(
#         approve=decline_in_chat, log=st.session_state.tool_log.append
#     )

# agent = st.session_state.agent
# s = agent.state

# # ---------- sidebar ----------
# with st.sidebar:
#     st.header("1. Your resume")
#     uploaded = st.file_uploader("Upload your resume (PDF)", type="pdf")
#     if uploaded:
#         write_if_changed(RESUME_PATH, uploaded.getvalue())
#         st.success("Resume ready")
#     elif os.path.exists(RESUME_PATH):
#         st.info("Using the saved resume in data/resume.pdf")
#     else:
#         st.warning("Upload your resume to begin")

#     st.divider()
#     st.header("Tracker")
#     counts = tracker.summary()
#     st.metric("Total applications", counts["total"])
#     for status_name in tracker.STATUSES:
#         if counts[status_name]:
#             st.write(f"{status_name}: {counts[status_name]}")

import csv
import io
import os
import shutil
import tempfile

import streamlit as st

import config
import workspace
from agent import JobAgent
from tools import tracker

st.set_page_config(page_title="Job Application Agent", page_icon="💼", layout="wide")

MAX_PDF_MB = 5
MAX_JOB_CHARS = 15000

# Local mode = your own computer with a .env key. Public mode = deployed online.
LOCAL_MODE = bool(os.getenv("GEMINI_API_KEY"))

# ---------- private workspace for this visitor ----------
if "workdir" not in st.session_state:
    st.session_state.workdir = "data" if LOCAL_MODE else tempfile.mkdtemp(prefix="jobagent_")
workspace.set_dir(st.session_state.workdir)
tracker.DB_PATH.set(workspace.p("tracker.db"))

RESUME_PATH = workspace.p("resume.pdf")
JOB_PATH = workspace.p("job.txt")

# ---------- API key (public visitors bring their own) ----------
if LOCAL_MODE and not st.session_state.get("api_key"):
    st.session_state.api_key = os.getenv("GEMINI_API_KEY")
config.current_key.set(st.session_state.get("api_key"))


def write_if_changed(path, content):
    """Write a file only if the content changed, so cached parsing stays valid."""
    data = content if isinstance(content, bytes) else content.encode("utf-8")
    if os.path.exists(path):
        with open(path, "rb") as f:
            if f.read() == data:
                return
    with open(path, "wb") as f:
        f.write(data)


def decline_in_chat(message):
    """In chat, saving needs the buttons in the other pages, so decline here."""
    return False


def check_key(key):
    """Make one tiny call to test the key. Returns None if it works, else the error text."""
    config.current_key.set(key)
    try:
        config.client.models.generate_content(model=config.MODEL, contents="Reply with OK")
        return None
    except Exception as e:
        return f"{type(e).__name__}: {e}"


# ---------- key gate ----------
if not st.session_state.get("api_key"):
    st.title("💼 Job Application Agent")
    st.write(
        "Compare your resume with a job post, get a match score and skill gaps, "
        "and get a tailored resume and cover letter written without invented facts."
    )
    st.info(
        "**Before you start**\n\n"
        "- This demo sends your resume and job text to Google's Gemini API using **your own free API key**, "
        "under Google's terms.\n"
        "- Your files are kept only in temporary storage for this session. Your key is kept in memory only, "
        "not written to disk or a database. Use **Delete my data** in the sidebar when you are done.\n"
        "- Prefer not to use your real resume? Click **Use the sample resume** after you start.\n"
        "- Get a free key at **aistudio.google.com** (sign in, click Get API key)."
    )
    key_input = st.text_input("Your Gemini API key", type="password")
    if st.button("Start", type="primary"):
        if not key_input.strip():
            st.error("Please paste your API key.")
        else:
            with st.spinner("Checking your key..."):
                problem = check_key(key_input.strip())
            if problem:
                st.error(
                    "That key did not work. Check that you copied the whole key. "
                    "If the message mentions 429 or 503, wait a minute and try again.\n\n"
                    f"Details: {problem[:200]}"
                )
            else:
                st.session_state.api_key = key_input.strip()
                st.rerun()
    st.stop()

# ---------- session state ----------
if "tool_log" not in st.session_state:
    st.session_state.tool_log = []
    st.session_state.messages = []
    st.session_state.saved_current = False
    st.session_state.agent = JobAgent(approve=decline_in_chat, log=lambda *a, **k: None)
    st.session_state.chat_agent = JobAgent(
        approve=decline_in_chat, log=st.session_state.tool_log.append
    )

agent = st.session_state.agent
s = agent.state

# ---------- sidebar ----------
with st.sidebar:
    st.header("1. Your resume")
    uploaded = st.file_uploader("Upload your resume (PDF)", type="pdf")
    if uploaded:
        if uploaded.size > MAX_PDF_MB * 1024 * 1024:
            st.error(f"That file is too large (max {MAX_PDF_MB} MB).")
        else:
            write_if_changed(RESUME_PATH, uploaded.getvalue())
            st.success("Resume ready")
    elif os.path.exists(RESUME_PATH):
        st.info("Using the resume you loaded earlier")
    else:
        st.warning("Upload your resume to begin")

    if not uploaded and not LOCAL_MODE:
        if st.button("Use the sample resume"):
            shutil.copy("sample_data/sample_resume.pdf", RESUME_PATH)
            st.rerun()

    st.divider()
    st.header("Tracker")
    counts = tracker.summary()
    st.metric("Total applications", counts["total"])
    for status_name in tracker.STATUSES:
        if counts[status_name]:
            st.write(f"{status_name}: {counts[status_name]}")

    rows_for_csv = tracker.list_applications()
    if rows_for_csv:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["id", "company", "title", "score", "status", "saved", "applied", "notes"])
        for r in rows_for_csv:
            writer.writerow([r["id"], r["company"], r["title"], r["score"], r["status"],
                             r["created_at"], r["applied_date"] or "", r["notes"] or ""])
        st.download_button("Download tracker (CSV)", buf.getvalue(),
                           file_name="applications.csv", mime="text/csv")

    if not LOCAL_MODE:
        st.caption("Your tracker is temporary and disappears when your session ends. Download it to keep it.")
        st.divider()
        if st.button("Delete my data and sign out"):
            shutil.rmtree(st.session_state.workdir, ignore_errors=True)
            st.session_state.clear()
            st.rerun()

st.title("💼 Job Application Agent")

page = st.radio(
    "Page",
    ["Analyze a job", "Tracker", "Chat with agent"],
    horizontal=True,
    label_visibility="collapsed",
)
st.divider()

# ======================= TAB 1: ANALYZE =======================
if page == "Analyze a job":
    if "flash" in st.session_state:
        st.success(st.session_state.pop("flash"))

    # job_text = st.text_area("2. Paste the job description", height=250)
    #     def load_sample_job():
    #     with open("sample_data/sample_job.txt", encoding="utf-8") as f:
    #         st.session_state.job_text = f.read()

    # if not LOCAL_MODE:
    #     st.button("Use the sample job", on_click=load_sample_job)
    # job_text = st.text_area("2. Paste the job description", height=250, key="job_text")

    def load_sample_job():
        with open("sample_data/sample_job.txt", encoding="utf-8") as f:
            st.session_state.job_text = f.read()

    if not LOCAL_MODE:
        st.button("Use the sample job", on_click=load_sample_job)
    job_text = st.text_area("2. Paste the job description", height=250, key="job_text")

    # if st.button("Analyze match", type="primary"):
    #     if not os.path.exists(RESUME_PATH):
    #         st.error("Upload your resume in the sidebar first.")
    #     elif len(job_text.strip()) < 50:
    #         st.error("Please paste a fuller job description.")
    #                 elif len(job_text) > MAX_JOB_CHARS:
    #         st.error(f"That is too long (max {MAX_JOB_CHARS} characters). Paste only the job description.")
    #     else:
    #         try:
    #             with st.spinner("Reading your resume and the job, then scoring the match..."):
    #                 write_if_changed(JOB_PATH, job_text.strip())
    #                 for step in (agent.tool_load_resume, agent.tool_load_job, agent.tool_analyze_match):
    #                     result = step()
    #                     if "error" in result:
    #                         raise RuntimeError(result["error"])
    #                 st.session_state.saved_current = False
    #         except Exception as e:
    #             st.error(f"Something went wrong: {e}")

    if st.button("Analyze match", type="primary"):
        if not os.path.exists(RESUME_PATH):
            st.error("Upload your resume in the sidebar first.")
        elif len(job_text.strip()) < 50:
            st.error("Please paste a fuller job description.")
        elif len(job_text) > MAX_JOB_CHARS:
            st.error(f"That is too long (max {MAX_JOB_CHARS} characters). Paste only the job description.")
        else:
            try:
                with st.spinner("Reading your resume and the job, then scoring the match..."):
                    write_if_changed(JOB_PATH, job_text.strip())
                    for step in (agent.tool_load_resume, agent.tool_load_job, agent.tool_analyze_match):
                        result = step()
                        if "error" in result:
                            raise RuntimeError(result["error"])
                    st.session_state.saved_current = False
            except Exception as e:
                st.error(f"Something went wrong: {e}")

    # ---- match results ----
    if s["analysis"] is not None:
        job, analysis, score = s["job"], s["analysis"], s["score"]

        st.divider()
        st.subheader(f"{job.title} at {job.company}")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Match score", f"{score['total']}/100")
        c2.metric("Required skills", f"{score['required']}/60")
        c3.metric("Preferred skills", f"{score['preferred']}/20")
        c4.metric("Experience", f"{score['experience']}/20")
        st.progress(score["total"] / 100)

        left, right = st.columns(2)
        with left:
            st.markdown("**Matched required skills**")
            for m in analysis.matched_required:
                st.write(f"✅ {m.skill}")
                st.caption(m.evidence)
            if not analysis.matched_required:
                st.write("None")
        with right:
            st.markdown("**Missing required skills**")
            for skill in analysis.missing_required:
                st.write(f"❌ {skill}")
            if not analysis.missing_required:
                st.write("None 🎉")
            if analysis.missing_preferred:
                st.markdown("**Missing nice-to-have skills**")
                for skill in analysis.missing_preferred:
                    st.write(f"➖ {skill}")

        with st.expander("Strengths and advice", expanded=True):
            st.markdown("**Your strengths for this role**")
            for item in analysis.strengths:
                st.write(f"- {item}")
            st.markdown("**How to close the gaps**")
            for item in analysis.gap_advice:
                st.write(f"- {item}")

        # ---- tailoring ----
        st.divider()
        if s["application"] is None:
            if st.button("Create tailored resume and cover letter"):
                try:
                    with st.spinner("Writing and fact-checking (this takes a little while)..."):
                        result = agent.tool_tailor_application()
                        if "error" in result:
                            raise RuntimeError(result["error"])
                except Exception as e:
                    st.error(f"Something went wrong: {e}")

        if s["application"] is not None:
            application = s["application"]
            st.subheader("Your tailored application")

            if s["safety_ok"]:
                st.success("Safety checks passed. Nothing was invented beyond your original resume.")
            else:
                st.warning("Safety checks flagged issues. Review these before using the output:")
                for note in s["safety_notes"]:
                    st.write(f"- {note}")

            t_resume, t_letter = st.tabs(["Tailored resume", "Cover letter"])
            with t_resume:
                st.markdown(s["resume_md"])
                st.download_button("Download resume (.md)", s["resume_md"], file_name="tailored_resume.md")
            with t_letter:
                st.write(application.cover_letter)
                st.download_button("Download cover letter (.md)", application.cover_letter, file_name="cover_letter.md")

            # ---- save with approval ----
            st.divider()
            st.subheader("Save to tracker")
            dup = tracker.find_duplicate(job.company, job.title)
            if dup:
                st.warning(f"You already saved this job as #{dup['id']} (status: {dup['status']}).")

            save_status = st.selectbox("Status", tracker.STATUSES, index=0)
            save_notes = st.text_input("Notes (optional)")

            allowed = True
            if not s["safety_ok"]:
                allowed = st.checkbox("I reviewed the flagged issues and still want to save")

            if st.session_state.saved_current:
                st.info("This application is already saved.")
            elif st.button("Approve and save", disabled=not allowed):
                app_id = tracker.add_application(
                    company=job.company,
                    title=job.title,
                    score=score["total"],
                    resume_text=s["resume_md"],
                    cover_letter=application.cover_letter,
                    location=job.location,
                    status=save_status,
                    notes=save_notes,
                )
                st.session_state.saved_current = True
                st.session_state.flash = f"Saved as application #{app_id}"
                st.rerun()

# ======================= TAB 2: TRACKER =======================
if page == "Tracker":
    rows = tracker.list_applications()
    if not rows:
        st.info("No applications yet. Analyze a job and save it to see it here.")
    else:
        st.dataframe(
            [
                {
                    "ID": r["id"],
                    "Company": r["company"],
                    "Role": r["title"],
                    "Score": r["score"],
                    "Status": r["status"],
                    "Saved": r["created_at"],
                    "Applied": r["applied_date"] or "",
                }
                for r in rows
            ],
            hide_index=True,
        )

        st.subheader("Update an application")
        labels = {r["id"]: f"#{r['id']}  {r['title']} at {r['company']}" for r in rows}
        chosen = st.selectbox("Select application", list(labels), format_func=lambda i: labels[i])
        current = tracker.get_application(chosen)

        new_status = st.selectbox(
            "New status", tracker.STATUSES, index=tracker.STATUSES.index(current["status"])
        )
        new_notes = st.text_input("Notes", value=current["notes"] or "")

        if st.button("Approve and update"):
            tracker.update_status(chosen, new_status, new_notes or None)
            st.session_state.flash = f"Updated #{chosen} to '{new_status}'"
            st.rerun()

        with st.expander("View saved resume and cover letter"):
            st.markdown(current["resume_text"] or "_Nothing saved._")
            st.divider()
            st.write(current["cover_letter"] or "_Nothing saved._")
            if current["resume_text"]:
                st.download_button("Download resume (.md)", current["resume_text"],
                                   file_name=f"resume_{chosen}.md", key=f"dl_r_{chosen}")
            if current["cover_letter"]:
                st.download_button("Download cover letter (.md)", current["cover_letter"],
                                   file_name=f"cover_letter_{chosen}.md", key=f"dl_c_{chosen}")

# ======================= TAB 3: CHAT =======================
if page == "Chat with agent":
    if not st.session_state.messages:
        st.markdown("### How can I help with your job search?")
        st.caption(
            "Try: 'How well does my resume match the job I pasted?' "
            "or 'Show my saved applications.' "
            "Saving and status changes need the approval buttons on the other pages, "
            "so the chat declines those."
        )

    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            st.write(m["content"])

    # Top level of the page (not inside a tab or column), so it pins to the bottom
    prompt = st.chat_input("Ask the agent...")

    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.write(prompt)

        with st.chat_message("assistant"):
            st.session_state.tool_log.clear()
            try:
                with st.spinner("The agent is working..."):
                    reply = st.session_state.chat_agent.run(prompt)
            except Exception as e:
                reply = f"Something went wrong: {e}"

            if st.session_state.tool_log:
                with st.expander("Tools the agent used"):
                    for line in st.session_state.tool_log:
                        st.code(line)
            st.write(reply)

        st.session_state.messages.append({"role": "assistant", "content": reply})