from pathlib import Path

import streamlit as st

quiz = st.Page("pages/Quiz_Maker.py", title="Quiz Maker", icon="📝", default=True)

if st.session_state.get("logged_in"):
    pages = [
        quiz,
        st.Page("pages/Ask_Your_Book.py", title="Ask Your Book", icon="📚"),
    ]
    if Path("pages/Agent.py").exists():
        pages.append(st.Page("pages/Agent.py", title="Teacher Agent", icon="🤖"))

    if st.sidebar.button("Log out"):
        st.session_state.clear()
        st.rerun()

    st.navigation(pages).run()
else:
    st.navigation([quiz], position="hidden").run()
