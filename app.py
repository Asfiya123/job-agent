import os

import streamlit as st

from agent import JobAgent
from tools import tracker

st.set_page_config(page_title="Job Application Agent", page_icon="💼", layout="wide")

os.makedirs("data", exist_ok=True)
RESUME_PATH = "data/resume.pdf"
JOB_PATH = "data/job.txt"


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
    """In chat, saving needs the buttons in the other tabs, so decline here."""
    return False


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
        write_if_changed(RESUME_PATH, uploaded.getvalue())
        st.success("Resume ready")
    elif os.path.exists(RESUME_PATH):
        st.info("Using the saved resume in data/resume.pdf")
    else:
        st.warning("Upload your resume to begin")

    st.divider()
    st.header("Tracker")
    counts = tracker.summary()
    st.metric("Total applications", counts["total"])
    for status_name in tracker.STATUSES:
        if counts[status_name]:
            st.write(f"{status_name}: {counts[status_name]}")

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

    job_text = st.text_area("2. Paste the job description", height=250)

    if st.button("Analyze match", type="primary"):
        if not os.path.exists(RESUME_PATH):
            st.error("Upload your resume in the sidebar first.")
        elif len(job_text.strip()) < 50:
            st.error("Please paste a fuller job description.")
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
            "Try: 'How well does my resume match data/job.txt?' "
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