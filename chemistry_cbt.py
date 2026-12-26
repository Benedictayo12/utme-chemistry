import streamlit as st
from google import genai
from google.genai.errors import APIError
from pydantic import BaseModel
from pypdf import PdfReader, PdfWriter
from streamlit_shortcuts import add_shortcuts
import time, glob, random, io

class Question(BaseModel):
    question_text: str
    page_reference: str
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    correct_letter: str
    explanation: str

class Quiz(BaseModel):
    questions: list[Question]

st.set_page_config(page_title="UTME Chemistry CBT Simulator", layout="wide")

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
    st.header("Exam Setup")
    student_name = st.text_input("Candidate Name")
    topics = st.multiselect(
        "Chemistry Topic(s)",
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
    num_q = st.slider("Number of Questions", 5, 40, 20)
    manual_mins = st.number_input("Set Time (Minutes)", min_value=1, max_value=120, value=15)

    if st.button("Start UTME Exam", use_container_width=True):
        if not student_name or not topics:
            st.warning("Enter your name and choose at least one topic!")
        else:
            selected_str = ", ".join(topics)
            with st.spinner("Generating UTME CBT Environment..."):
                try:
                    pdf_slice, p_start, p_end = create_random_pdf_slice(max_pages=45)
                    pdf_doc = client.files.upload(file=pdf_slice, config={"mime_type": "application/pdf"})
                    while pdf_doc.state.name == "PROCESSING":
                        time.sleep(1)
                        pdf_doc = client.files.get(name=pdf_doc.name)

                    prompt = (
                        f"Extract {num_q} past UTME Chemistry questions on: {selected_str} "
                        f"from these scanned PDF pages (pages {p_start} to {p_end}). "
                        "Clean up all chemical formulas and numbers. "
                        "Provide option_a, option_b, option_c, option_d WITHOUT prefix letters (do not write 'A.' inside the option text). "
                        "Set correct_letter strictly to 'A', 'B', 'C', or 'D'. "
                        "In explanation, clearly explain why the correct option is right AND why the other options are wrong. "
                        "Note original textbook page in page_reference if a diagram is needed."
                    )
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=[pdf_doc, prompt],
                        config={"response_mime_type": "application/json", "response_schema": Quiz}
                    )
                    st.session_state.quiz = Quiz.model_validate_json(response.text)
                    st.session_state.start_time = time.time()
                    st.session_state.duration = int(manual_mins * 60)
                    st.session_state.submitted = False
                    st.session_state.student = student_name
                    st.session_state.chosen_topics = selected_str
                    st.session_state.current_q = 0
                    st.session_state.answers = {}
                    st.rerun()
                except APIError as e:
                    st.error(f"Google API Error ({e.code}): {e.message}")
                except Exception as e:
                    st.error(f"Unexpected Error: {e}")

    st.divider()
    with st.expander("UTME Calculator", expanded=True):
        if "calc_display" not in st.session_state:
            st.session_state.calc_display = ""
        st.text_input("Display", value=st.session_state.calc_display, key="calc_box", disabled=True, label_visibility="collapsed")

        def calc_press(val):
            if val == "C":
                st.session_state.calc_display = ""
            elif val == "=":
                try:
                    expr = st.session_state.calc_display.replace("×", "*").replace("÷", "/")
                    st.session_state.calc_display = str(round(eval(expr), 6))
                except Exception:
                    st.session_state.calc_display = "Error"
            else:
                st.session_state.calc_display += str(val)

        rows = [
            ["7", "8", "9", "÷"],
            ["4", "5", "6", "×"],
            ["1", "2", "3", "-"],
            ["C", "0", ".", "+"],
            ["="]
        ]
        for r_idx, row in enumerate(rows):
            cols = st.columns(len(row))
            for c_idx, btn in enumerate(row):
                cols[c_idx].button(btn, key=f"calc_{r_idx}_{c_idx}", on_click=calc_press, args=(btn,), use_container_width=True)
@st.fragment(run_every=1)
def show_timer():
    if "start_time" in st.session_state and not st.session_state.submitted:
        elapsed = int(time.time() - st.session_state.start_time)
        remaining = max(0, st.session_state.duration - elapsed)
        mins, secs = divmod(remaining, 60)
        if remaining <= 60:
            st.error(f"TIME REMAINING: {mins:02d}:{secs:02d}")
        else:
            st.success(f"TIME REMAINING: {mins:02d}:{secs:02d}")
        if remaining == 0:
            st.session_state.submitted = True
            st.rerun()

if "quiz" not in st.session_state:
    st.title("JAMB UTME CHEMISTRY CBT SIMULATOR")
    st.info("Open the sidebar on the left, enter your name, select your Chemistry topic(s), set your time, and click Start UTME Exam.")

elif not st.session_state.submitted:
    questions = st.session_state.quiz.questions
    total_q = len(questions)
    idx = st.session_state.current_q
    q = questions[idx]

    st.subheader(f"JAMB UTME CHEMISTRY  |  CANDIDATE: {st.session_state.student.upper()}")

    top_col1, top_col2 = st.columns([2, 1])
    with top_col1:
        st.caption(f"Topics: {st.session_state.chosen_topics}")
    with top_col2:
        show_timer()

    st.divider()
    st.markdown(f"### Question {idx + 1} of {total_q}")
    st.info(q.question_text)
    if q.page_reference:
        st.caption(f"Textbook Diagram Reference: {q.page_reference}")

    opts_map = {
        "A": f"A.  {q.option_a}",
        "B": f"B.  {q.option_b}",
        "C": f"C.  {q.option_c}",
        "D": f"D.  {q.option_d}",
    }
    saved_letter = st.session_state.answers.get(idx)
    default_index = ["A", "B", "C", "D"].index(saved_letter) if saved_letter in ["A", "B", "C", "D"] else None

    chosen_display = st.radio(
        "Select Answer (or press A, B, C, D on keyboard):",
        list(opts_map.values()),
        index=default_index,
        key=f"radio_{idx}"
    )
    if chosen_display:
        st.session_state.answers[idx] = chosen_display[0]

    st.divider()

    def select_letter(letter):
        st.session_state.answers[idx] = letter

    def go_prev():
        if st.session_state.current_q > 0:
            st.session_state.current_q -= 1

    def go_next():
        if st.session_state.current_q < total_q - 1:
            st.session_state.current_q += 1

    def submit_exam():
        st.session_state.submitted = True

    nav1, nav2, nav3, nav4 = st.columns([1, 1, 1, 1])
    with nav1:
        st.button("Previous (P)", on_click=go_prev, disabled=(idx == 0), use_container_width=True)
    with nav2:
        st.button("Next (N)", on_click=go_next, disabled=(idx == total_q - 1), use_container_width=True)
    with nav4:
        st.button("Submit Exam (S)", on_click=submit_exam, type="primary", use_container_width=True)

    sc1, sc2, sc3, sc4 = st.columns(4)
    with sc1:
        st.button("Option A", on_click=select_letter, args=("A",), key="btn_a")
    with sc2:
        st.button("Option B", on_click=select_letter, args=("B",), key="btn_b")
    with sc3:
        st.button("Option C", on_click=select_letter, args=("C",), key="btn_c")
    with sc4:
        st.button("Option D", on_click=select_letter, args=("D",), key="btn_d")

    add_shortcuts(
        btn_a="a",
        btn_b="b",
        btn_c="c",
        btn_d="d",
        **{"Next (N)": "n", "Previous (P)": "p", "Submit Exam (S)": "s"}
    )

    st.caption("UTME Keyboard Shortcuts: Press A, B, C, D to pick an option | N = Next | P = Previous | S = Submit")
    st.divider()

    st.write("**Question Navigator:**  **[ # ]** = Active (Black)  |  **# (Done)** = Answered (Green)  |  **#** = Unanswered (White)")
    cols_per_row = 10
    for row_start in range(0, total_q, cols_per_row):
        grid_cols = st.columns(cols_per_row)
        for offset in range(cols_per_row):
            q_num = row_start + offset
            if q_num < total_q:
                if q_num == idx:
                    btn_type = "primary"
                    label = f"[{q_num + 1}]"
                elif q_num in st.session_state.answers:
                    btn_type = "secondary"
                    label = f":green[**{q_num + 1} ✓**]"
                else:
                    btn_type = "secondary"
                    label = f"{q_num + 1}"

                if grid_cols[offset].button(label, key=f"grid_{q_num}", type=btn_type, use_container_width=True):
                    st.session_state.current_q = q_num
                    st.rerun()

else:
    questions = st.session_state.quiz.questions
    total_q = len(questions)
    score = sum(1 for i, q in enumerate(questions) if st.session_state.answers.get(i) == q.correct_letter)
    pct = round((score / total_q) * 100, 1)

    st.title(f"UTME RESULT SLIP — {st.session_state.student.upper()}")
    m1, m2, m3 = st.columns(3)
    m1.metric("Score", f"{score} / {total_q}")
    m2.metric("Percentage", f"{pct}%")
    m3.metric("UTME Equivalent (over 100)", f"{round(pct)} / 100")

    if st.button("Take Another Test", type="primary"):
        del st.session_state.quiz
        st.rerun()

    st.divider()
    st.subheader("Detailed Question-by-Question Review")

    for i, q in enumerate(questions):
        user_choice = st.session_state.answers.get(i)
        correct = q.correct_letter
        opts = {"A": q.option_a, "B": q.option_b, "C": q.option_c, "D": q.option_d}

        st.markdown(f"### Question {i + 1}")
        st.write(q.question_text)

        for letter, text in opts.items():
            if letter == correct and letter == user_choice:
                st.success(f"CORRECT: {letter}. {text}  (Your Choice)")
            elif letter == correct:
                st.success(f"CORRECT ANSWER: {letter}. {text}")
            elif letter == user_choice:
                st.error(f"WRONG: {letter}. {text}  (Your Choice)")
            else:
                st.write(f"• {letter}. {text}")

        if not user_choice:
            st.warning("You did not answer this question.")

        st.info(f"Explanation (Why {correct} is right & why other options are wrong):\n\n{q.explanation}")
        st.divider()
