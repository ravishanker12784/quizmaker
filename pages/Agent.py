"""Streamlit page for a teacher agent that searches saved textbook chunks."""

from typing import Any, cast

import streamlit as st
from fpdf import FPDF
from google import genai
from google.genai import types
from supabase import create_client

# Reuse the login state from the main Quiz Maker page.
if not st.session_state.get("logged_in"):
    st.warning("Please log in on the Quiz Maker page first.")
    st.stop()

# Initialize external services once when this page is rendered.
client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
db = create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])


def list_books() -> list[str]:
    """List the names of all saved books."""
    # Show tool activity so the user knows the agent is retrieving saved data.
    st.write("🔧 Checking saved books")
    data = db.table("book_chunks").select("book").eq("part", 0).execute().data
    return [str(row["book"]) for row in cast(list[dict[str, Any]], data)]


def search_book(book_name: str, query: str) -> list[str]:
    """Find passages in a saved book. Use the exact name from list_books."""
    # Display the search action, then embed the question for vector matching.
    st.write(f"🔧 Searching {book_name}: {query}")
    result = client.models.embed_content(
        model="gemini-embedding-001",
        contents=query,
        config=types.EmbedContentConfig(
            task_type="RETRIEVAL_QUERY", output_dimensionality=768),
    )
    vector = cast(Any, result.embeddings)[0].values
    # Ask Supabase for the chunks with embeddings closest to the query.
    found = db.rpc(
        "match_chunks",
        {"query_embedding": vector, "book_name": book_name}).execute()
    return [str(row["content"]) for row in cast(list[dict[str, Any]], found.data)]


def make_pdf(text):
    """Create a PDF that supports English and Devanagari text."""
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("DejaVu", "", "DejaVuSans.ttf")
    pdf.add_font("Hindi", "", "NotoSansDevanagari-Regular.ttf")
    pdf.set_font("DejaVu", size=12)
    pdf.set_fallback_fonts(["Hindi"])
    pdf.set_text_shaping(True)
    pdf.multi_cell(0, 7, text, align="L")
    return bytes(pdf.output())


st.title("Teacher Agent")
# Capture the teacher's instruction and run the agent only when it is non-empty.
task = st.text_area("What should I do?")

if st.button("Run agent") and task.strip():
    # Remove a previous answer before starting a fresh agent response.
    st.session_state.pop("agent_answer", None)
    try:
        with st.spinner("Working..."):
            response = client.models.generate_content(
                model="gemini-3.8-flash",
                contents=task,
                # Enable automatic calls to the book search tools with a call limit.
                config=types.GenerateContentConfig(
                    system_instruction=(
                        "You help teachers. For book questions, list the books, "
                        "then search the right one. Use only what you find and "
                        "say if it is not enough. Use plain text."
                    ),
                    tools=[list_books, search_book],
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(
                        maximum_remote_calls=6),
                ),
            )
        st.session_state["agent_answer"] = response.text or "No answer. Try again."
    except Exception as e:
        st.error(f"Something went wrong: {e}")

# Let the teacher review and edit the answer before exporting it.
if "agent_answer" in st.session_state:
    text = st.text_area(
        "Edit before downloading",
        value=st.session_state["agent_answer"],
        height=350,
        key=f"agent_{hash(st.session_state['agent_answer'])}",
    )
    st.download_button(
        "Download PDF", data=make_pdf(text), file_name="agent.pdf",
        mime="application/pdf", on_click="ignore")