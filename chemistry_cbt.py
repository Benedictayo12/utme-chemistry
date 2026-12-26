import streamlit as st
from google import genai
from google.genai.errors import APIError
from pydantic import BaseModel
from pypdf import PdfReader, PdfWriter
import time, glob, random, io

class Question(BaseModel):
    question_text: str
    page_reference: str
    options: list[str]
    correct_answer: str
    explanation: str

class Quiz(BaseModel):
    questions: list[Question]

st.set_page_config(page_title="UTME Chemistry CBT", layout="centered")
st.title("🧪 UTME Chemistry CBT")

api_key = st.secrets["GEMINI_API_KEY"]
client = genai.Client(api_key=api_key)

def create_random_pdf_slice(max_pages=45):
    pdf_files = glob.glob("*.pdf")
    if not pdf_files:
        st.error("No PDF file found in the GitHub repository!")
        st.stop()
    reader = PdfReader(pdf_files[0])
    total_pages = len(reader.pages)
    start_page = random.randint(0, max(0, total_pages - max_pages))
    end_page = min(total_pages, start_page + max_pages)

    writer = PdfWriter()
    for p in range(start_page, end_page):
        writer.add_page(reader.pages[p])

    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    return buf, start_page + 1, end_page

with st.sidebar:
    st.header("Start Your Test")
    student_name = st.text_input("Enter Your Name")
    topics = st.multiselect(
        "Choose Chemistry Topic(s)",
        [
            "1. Separation & Purification",
            "2. Chemical Combination",
            "3. Kinetic Theory & Gas Laws",
            "4. Atomic Structure & Bonding",
            "5. Air",
            "6. Water",
            "7. Solubility",
            "8. Environmental Pollution",
            "9. Acids, Bases & Salts",
            "10. Oxidation & Reduction (Redox)",
            "11. Electrolysis",
            "12. Energy Changes",
            "13. Rates of Chemical Reaction",
            "14. Chemical Equilibria",
            "15. Non-metals & Compounds",
            "16. Metals & Compounds",
            "17. Organic Compounds",
            "18. Chemistry & Industry"
        ],
        default=["1. Separation & Purification"]
    )
    num_q = st.slider("Number of Questions", 5, 40, 15)
    seconds_per_q = 45
    st.info(f"⏱️ Time: {(num_q * seconds_per_q) // 60} mins {(num_q * seconds_per_q) % 60} secs")

    if st.button("Start Exam"):
        if not student_name or not topics:
            st.warning("Please enter your name and pick at least one topic!")
        else:
            selected_str = ", ".join(topics)
            with st.spinner("Scanning pages and building your Chemistry test..."):
                try:
                    pdf_slice, p_start, p_end = create_random_pdf_slice(max_pages=45)
                    pdf_doc = client.files.upload(file=pdf_slice, config={"mime_type": "application/pdf"})
                    while pdf_doc.state.name == "PROCESSING":
                        time.sleep(1)
                        pdf_doc = client.files.get(name=pdf_doc.name)

                    prompt = (
                        f"Extract {num_q} past UTME Chemistry questions on: {selected_str} "
                        f"from these scanned PDF pages (pages {p_start} to {p_end} of the textbook). "
                        "Fix any blurry chemical formulas or numbers. Ensure correct_answer matches one option word-for-word. "
                        "Note the original textbook page number in page_reference if a diagram or table is needed."
                    )
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=[pdf_doc, prompt],
                        config={"response_mime_type": "application/json", "response_schema": Quiz}
                    )
                    st.session_state.quiz = Quiz.model_validate_json(response.text)
                    st.session_state.start_time = time.time()
                    st.session_state.duration = num_q * seconds_per_q
                    st.session_state.submitted = False
                    st.session_state.student = student_name
                    st.session_state.chosen_topics = selected_str
                    st.rerun()
                except APIError as e:
                    st.error(f"Google API Error ({e.code}): {e.message}")
                except Exception as e:
                    st.error(f"Unexpected Error: {e}")

@st.fragment(run_every=1)
def show_timer():
    if "start_time" in st.session_state and not st.session_state.submitted:
        elapsed = int(time.time() - st.session_state.start_time)
        remaining = max(0, st.session_state.duration - elapsed)
        mins, secs = divmod(remaining, 60)
        st.warning(f"⏱️ Time Left: {mins:02d}:{secs:02d}")
        if remaining == 0:
            st.session_state.submitted = True
            st.rerun()

if "quiz" in st.session_state:
    show_timer()
    st.write(f"**Student:** {st.session_state.student}")
    st.caption(f"**Topics:** {st.session_state.chosen_topics}")
    st.divider()

    user_answers = {}
    for i, q in enumerate(st.session_state.quiz.questions):
        st.subheader(f"Question {i+1}")
        st.write(q.question_text)
        if q.page_reference:
            st.caption(f"📄 Diagram Reference: {q.page_reference}")
        user_answers[i] = st.radio("Select option:", q.options, key=f"q_{i}", index=None, disabled=st.session_state.submitted)

    if not st.session_state.submitted and st.button("Submit Exam", type="primary"):
        st.session_state.submitted = True
        st.rerun()

    if st.session_state.submitted:
        st.header("📊 Results")
        score = 0
        for i, q in enumerate(st.session_state.quiz.questions):
            if user_answers.get(i) == q.correct_answer:
                score += 1
                st.success(f"Q{i+1}: Correct! ({q.correct_answer})")
            else:
                st.error(f"Q{i+1}: Wrong. You picked `{user_answers.get(i)}` | Correct: **{q.correct_answer}**")
            st.info(f"Explanation: {q.explanation}")
        st.metric("Final Score", f"{score} / {len(st.session_state.quiz.questions)}")
