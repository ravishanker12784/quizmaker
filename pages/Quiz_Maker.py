"""Streamlit quiz-maker app for creating, editing, and downloading question papers."""

import time
import streamlit as st
from fpdf import FPDF
from google import genai
from google.genai import types
from typing import Any, cast

# Gate the app behind a password before rendering quiz controls.
if not st.session_state.get("logged_in"):
    st.title("Quiz Maker Login")
    with st.form("login"):
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Log in")

    if submitted:
        if password == st.secrets["APP_PASSWORD"]:
            st.session_state["logged_in"] = True
            st.rerun()
        else:
            st.error("Wrong password. Please try again.")
    st.stop()

st.title("Quiz Maker")


def make_pdf(text):
    """Create a PDF with English and Devanagari font support."""
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("DejaVu", "", "DejaVuSans.ttf")
    pdf.add_font("Hindi", "", "NotoSansDevanagari-Regular.ttf")
    pdf.set_font("DejaVu", size=12)
    pdf.set_fallback_fonts(["Hindi"])
    pdf.set_text_shaping(True)
    pdf.multi_cell(0, 7, text, align="L")
    return bytes(pdf.output())


def create_quiz(source, key, file=None):
    """Collect paper settings and ask Gemini to generate the quiz."""
    paper = st.selectbox(
        "Paper type", ["Objective (MCQ)", "Subjective", "Mock test"], key=f"paper_{key}")
    level = st.selectbox("Difficulty", ["Easy", "Medium", "Hard"], key=f"level_{key}")
    grade = st.selectbox("Class", [6, 7, 8, 9, 10, 11, 12], key=f"class_{key}")
    language = st.selectbox(
        "Language", ["English", "Hindi", "Hindi and English"], key=f"lang_{key}")

    # Reset question counts before applying paper-type-specific constraints.
    mcq = short = long = 0
    if paper != "Subjective":
        mcq = st.slider("MCQs (1 mark each)", 1, 20, 5, key=f"mcq_{key}")
    if paper != "Objective (MCQ)":
        short = st.slider("Short questions (3 marks each)", 1, 10, 3, key=f"short_{key}")
        long = st.slider("Long questions (5 marks each)", 1, 5, 2, key=f"long_{key}")
    total = mcq + short * 3 + long * 5
    st.write(f"Total marks: {total}")

    if st.button("Create paper", key=f"button_{key}"):
        # Clear the previous result so a new request cannot reuse stale output.
        st.session_state.pop(key, None)
        if not source:
            st.warning("Please add a topic, or a PDF and chapter name.")
            return

        # Build a precise prompt so the model follows mark, section, and language rules.
        prompt = (
            f"Write a {level.lower()} question paper for Class {grade} "
            f"students in India {source}. "
        )
        if mcq:
            prompt += (
                f"Include exactly {mcq} multiple-choice questions of 1 mark, "
                "with 4 options each, one per line. "
            )
        if short:
            prompt += (
                f"Include exactly {short} short-answer questions of 3 marks "
                f"and {long} long-answer questions of 5 marks. "
            )
        if paper == "Mock test":
            prompt += (
                "Start with a title, a suitable time limit, maximum marks "
                f"{total} and brief instructions. Use separate sections. "
            )
        if language == "Hindi":
            prompt += "Write everything in Hindi. "
        elif language == "Hindi and English":
            prompt += "Write everything in English, each line followed by Hindi. "
        prompt += (
            "Show marks for each question. Do not include answers in the paper. "
            "After all the questions, write a line containing only "
            "===ANSWERS=== exactly, then the answer key. For subjective "
            "questions, give model answers with marking points. "
            "Use plain text only, without Markdown."
        )

        # Include the PDF as an additional prompt part when a book is uploaded.
        contents: list[str | types.Part] = [prompt]
        if file:
            contents.append(types.Part.from_bytes(
                data=file.getvalue(), mime_type="application/pdf"))

        client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
        # Try fallback models and briefly retry temporary Gemini 503 responses.
        error = None
        with st.spinner("Writing your paper..."):
            for model in ["gemini-3.8-flash", "gemini-3.5-flash"]:
                for attempt in range(3):
                    try:
                        response = client.models.generate_content(
                            model=model, contents=contents)
                        st.session_state[key] = response.text
                        break
                    except Exception as e:
                        error = e
                        if "503" not in str(e):
                            break
                        time.sleep(2 ** attempt)
                if key in st.session_state:
                    break
        if key not in st.session_state:
            st.error(f"Could not create the paper: {error}")


def show_quiz(key):
    """Split the response into questions and answers, then offer a PDF download."""
    if key not in st.session_state:
        return
    # The required marker separates student-facing questions from the answer key.
    questions, marker, answers = st.session_state[key].partition("===ANSWERS===")
    if not marker:
        st.warning("Answers weren't separated. Please create the paper again.")
        return
    choice = st.radio("Version", ["Without answers", "With answers"], key=f"version_{key}")
    output = questions.strip()
    if choice == "With answers":
        output += "\n\nAnswer Key\n" + answers.strip()
    output = st.text_area(
        "Edit the paper before downloading",
        value=output,
        height=400,
        key=f"edit_{key}_{choice}_{hash(st.session_state[key])}",
    )
    st.download_button(
        "Download PDF", data=make_pdf(output), file_name="quiz.pdf",
        mime="application/pdf", on_click="ignore", key=f"download_{key}")


# Present topic and PDF/syllabus sources as separate input flows.
topic_tab, book_tab = st.tabs(["From topic", "From book or syllabus"])

with topic_tab:
    topic = st.text_input("Topic").strip()
    create_quiz(f"about {topic}" if topic else "", "topic")
    show_quiz("topic")

with book_tab:
    book = st.file_uploader("Upload a PDF (up to 10 MB)", type="pdf", max_upload_size=10)
    chapter = st.text_input("Chapter or unit name").strip()
    source = ""
    if book and chapter:
        source = f"using only the attached PDF, from this chapter or unit: {chapter}"
    create_quiz(source, "book", book)
    show_quiz("book")