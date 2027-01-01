"""Streamlit app that answers questions from the text of an uploaded PDF."""

import numpy as np
import streamlit as st
from google import genai
from google.genai import types
from pypdf import PdfReader
from fpdf import FPDF
from supabase import create_client
from typing import Any, cast
if not st.session_state.get("logged_in"):
    st.warning("Please log in on the main page first.")
    st.page_link("pages/Quiz_Maker.py", label="Go to login")
    st.stop()
# Share one Gemini client across embedding and answer-generation requests.
client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])

db = create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])

def embed(texts, task_type):
    response = client.models.embed_content(
        model="gemini-embedding-001",
        contents=texts,
                    config=types.EmbedContentConfig(
                task_type=task_type, output_dimensionality=768),
    )
    embeddings = response.embeddings
    if embeddings is None:
        return np.empty((0, 0))
    return np.asarray([item.values for item in embeddings])


def build_index(book):
    chunks = []
    reader = PdfReader(book)
    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        for start in range(0, len(text), 1000):
            chunk = text[start : start + 1000].strip()
            if chunk:
                chunks.append(f"[Page {page_number}] {chunk}")

    if not chunks:
        return [], np.empty((0, 0))
    return chunks, embed(chunks, "RETRIEVAL_DOCUMENT")


def make_pdf(text):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("DejaVu", "", "DejaVuSans.ttf")
    pdf.add_font("Hindi", "", "NotoSansDevanagari-Regular.ttf")
    pdf.set_font("DejaVu", size=12)
    pdf.set_fallback_fonts(["Hindi"])
    pdf.set_text_shaping(True)
    pdf.multi_cell(0, 7, text, align="L")
    return bytes(pdf.output())


st.title("Ask Your Book")

book = st.file_uploader("Add a new chapter (PDF)", type="pdf")
if book and st.button("Save book"):
    with st.spinner("Saving..."):
        chunks, vectors = build_index(book)
        if not chunks:
            st.error("No text found in this PDF.")
        else:
            rows = [
                {"book": book.name, "part": i, "content": c, "embedding": v.tolist()}
                for i, (c, v) in enumerate(zip(chunks, vectors))
            ]
            db.table("book_chunks").delete().eq("book", book.name).execute()
            db.table("book_chunks").insert(rows).execute()
            st.success(f"Saved {len(rows)} chunks.")

saved = db.table("book_chunks").select("book").eq("part", 0).execute().data
rows_saved = cast(list[dict[str, Any]], saved)
name = st.selectbox("Choose a saved book", [row["book"] for row in rows_saved])
question = st.text_input("Your question")

if st.button("Ask") and name and question:
    st.session_state.pop("answer", None)
    query = embed([question], "RETRIEVAL_QUERY")[0].tolist()
    found = db.rpc(
        "match_chunks", {"query_embedding": query, "book_name": name}).execute()
    found_rows = cast(list[dict[str, Any]], found.data)
    best = [str(row["content"]) for row in found_rows]

    with st.spinner("Reading your book..."):
        answer = client.models.generate_content(
            model="gemini-3.8-flash",
            contents=(
                "Answer only from the context. If the answer is not there, "
                "say you don't know. Mention page numbers. "
                "Use plain text only, without Markdown.\n\n"
                "Context:\n" + "\n\n".join(best) + f"\n\nQuestion: {question}"
            ),
        )
    st.session_state["answer"] = f"Question: {question}\n\n{answer.text}"
    st.session_state["pieces"] = best

if "answer" in st.session_state:
    edited = st.text_area(
        "Edit before downloading",
        value=st.session_state["answer"],
        height=300,
        key=f"edit_{hash(st.session_state['answer'])}",
    )
    st.download_button(
        "Download PDF", data=make_pdf(edited), file_name="answer.pdf",
        mime="application/pdf", on_click="ignore")
    with st.expander("Pieces used"):
        st.write(st.session_state["pieces"])