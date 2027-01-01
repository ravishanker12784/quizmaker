import streamlit as st

page = st.navigation([
    st.Page("pages/Quiz_Maker.py", title="Quiz Maker", icon="📝", default=True),
    st.Page("pages/Ask_Your_Book.py", title="Ask Your Book", icon="📚"),
])
# Logging out clears generated papers and login state from session state.
if st.session_state.get("logged_in"):
    if st.sidebar.button("Log out"):
        st.session_state.clear()
        st.rerun()
page.run()
