import glob
import json
import os
import random

import faiss
import numpy as np
import pdfplumber
from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory, session
from openai import OpenAI

load_dotenv()

app = Flask(
    __name__,
    static_folder=os.path.join(os.path.dirname(__file__), "frontend", "dist"),
    static_url_path="",
)
app.secret_key = os.getenv("SECRET_KEY", "change-me-in-production")

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

EMBEDDING_MODEL = "text-embedding-3-small"
CHAT_MODEL      = "gpt-4.1-mini"
DATA_DIR        = os.path.join(os.path.dirname(__file__), "data")

CHUNK_SIZE    = 300
CHUNK_OVERLAP = 50
TOP_K         = 3
MAX_ATTEMPTS  = 3
RECENT_WINDOW = 20

# ---------------------------------------------------------------------------
# Knowledge base
# ---------------------------------------------------------------------------

kb_chunks: list[str]                = []
kb_index:  faiss.IndexFlatIP | None = None
kb_error:  str | None               = None


def extract_text_from_txt(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read().strip()


def extract_text_from_pdf(path: str) -> str:
    pages = []
    try:
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                try:
                    text = page.extract_text()
                    if text:
                        pages.append(text.strip())
                except Exception:
                    pass
    except Exception as exc:
        print(f"[KB] Could not read PDF {path}: {exc}")
    return "\n\n".join(pages)


def load_all_documents(data_dir: str) -> str:
    all_text = []
    txt_files = sorted(glob.glob(os.path.join(data_dir, "*.txt")))
    pdf_files = sorted(glob.glob(os.path.join(data_dir, "*.pdf")))

    for path in txt_files + pdf_files:
        print(f"[KB] Loading {os.path.basename(path)}")
        text = extract_text_from_pdf(path) if path.endswith(".pdf") else extract_text_from_txt(path)
        if text:
            all_text.append(text)

    return "\n\n".join(all_text)


def chunk_text(text: str) -> list[str]:
    words = text.split()
    result = []
    i = 0
    while i < len(words):
        result.append(" ".join(words[i:i + CHUNK_SIZE]))
        i += CHUNK_SIZE - CHUNK_OVERLAP
    return result


def get_embeddings(texts: list[str]) -> np.ndarray:
    response = client.embeddings.create(model=EMBEDDING_MODEL, input=texts)
    return np.array([r.embedding for r in response.data], dtype=np.float32)


def build_knowledge_base() -> None:
    global kb_chunks, kb_index, kb_error

    if not os.path.isdir(DATA_DIR):
        kb_error = f"Data directory not found: {DATA_DIR}"
        print(kb_error)
        return

    combined_text = load_all_documents(DATA_DIR)

    if not combined_text:
        kb_error = "No readable content found in data directory."
        print(kb_error)
        return

    print("[KB] Chunking...")
    kb_chunks = chunk_text(combined_text)
    print(f"[KB] {len(kb_chunks)} chunks. Creating embeddings...")

    try:
        vectors = get_embeddings(kb_chunks)
    except Exception as exc:
        kb_error = f"Embedding error: {exc}"
        print(kb_error)
        return

    faiss.normalize_L2(vectors)
    dim = vectors.shape[1]
    kb_index = faiss.IndexFlatIP(dim)
    kb_index.add(vectors)
    print(f"[KB] Ready — {kb_index.ntotal} vectors")


def retrieve_indices(query: str) -> list[int]:
    vec = get_embeddings([query])
    faiss.normalize_L2(vec)
    _, ids = kb_index.search(vec, TOP_K)
    return [int(i) for i in ids[0] if i >= 0]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def format_history(conversation: list[dict]) -> str:
    if not conversation:
        return "No previous conversation."
    lines = []
    for msg in conversation:
        role = msg.get("role", "unknown").capitalize()
        text = msg.get("text", "")
        lines.append(f"{role}: {text}")
    return "\n".join(lines)


def pick_question_chunk() -> int:
    recent = session.get("recent_chunk_ids", [])
    candidates = [i for i in range(len(kb_chunks)) if i not in recent]

    if not candidates:
        recent = []
        candidates = list(range(len(kb_chunks)))

    chosen = random.choice(candidates)
    recent.append(chosen)
    session["recent_chunk_ids"] = recent[-RECENT_WINDOW:]
    session.modified = True
    return chosen


def generate_question(chunk_idx: int) -> str:
    start = max(0, chunk_idx - 1)
    end   = min(len(kb_chunks), chunk_idx + 2)
    context = "\n\n---\n\n".join(kb_chunks[start:end])

    prev = session.get("prev_questions", [])
    avoid = ""
    if prev:
        avoid = (
            "\n\nAvoid repeating these previous exercises:\n"
            + "\n".join(f"- {q}" for q in prev[-6:])
        )

    prompt = (
        "You are a strict but encouraging memorization coach.\n\n"
        "Using ONLY the excerpt below, create ONE interactive recall exercise.\n\n"
        "IMPORTANT:\n"
        "- NEVER reveal the answer\n"
        "- NEVER complete the sentence yourself\n"
        "- Force active recall\n"
        "- Use the actual wording and flow of the excerpt\n"
        "- Make the student continue the text from memory\n\n"
        "GOOD exercise styles:\n"
        "- Continue the sentence\n"
        "- Fill in the missing words\n"
        "- What comes next?\n"
        "- Complete the dialogue\n"
        "- Recall the next event\n\n"
        "BAD exercise styles:\n"
        "- Abstract analysis questions\n"
        "- Generic 'why' questions\n"
        "- Philosophical questions\n\n"
        f"Excerpt:\n{context}"
        f"{avoid}\n\n"
        "Return ONLY the exercise."
    )

    response = client.chat.completions.create(
        model=CHAT_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=120,
    )
    return response.choices[0].message.content.strip()


def evaluate_attempt(
    question: str,
    user_answer: str,
    chunk_ids: list[int],
    conversation: list[dict],
    attempt_num: int,
    is_final: bool,
) -> dict:
    context = "\n\n---\n\n".join(kb_chunks[i] for i in chunk_ids)
    history = format_history(conversation)

    if is_final:
        wrong_guide = (
            "The student used all attempts.\n"
            "Reveal the correct answer clearly.\n"
            "Be warm and encouraging."
        )
    elif attempt_num == 1:
        wrong_guide = (
            "Give a subtle hint.\n"
            "DO NOT reveal the answer.\n"
            "DO NOT complete the sentence.\n"
            "Guide the student's memory."
        )
    else:
        wrong_guide = (
            "Give a stronger hint.\n"
            "Still DO NOT reveal the full answer.\n"
            "Help the student remember."
        )

    prompt = (
        "You are a strict but supportive memorization coach.\n\n"
        "IMPORTANT RULES:\n"
        "- NEVER reveal the answer unless this is the final attempt\n"
        "- NEVER complete the sentence for the student\n"
        "- NEVER give away the exact wording too early\n"
        "- The student's brain must do the remembering\n"
        "- Behave like a rehearsal coach\n\n"
        f"Context:\n{context}\n\n"
        f"Question:\n{question}\n\n"
        f"Conversation history:\n{history}\n\n"
        f"Student answer:\n{user_answer}\n\n"
        "Determine whether the student is correct.\n\n"
        "If correct:\n"
        "- congratulate briefly\n"
        "- reinforce the remembered idea\n\n"
        f"If incorrect:\n{wrong_guide}\n\n"
        "Respond ONLY as JSON:\n"
        '{"is_correct": true, "message": "..."}'
    )

    response = client.chat.completions.create(
        model=CHAT_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=250,
        response_format={"type": "json_object"},
    )
    return json.loads(response.choices[0].message.content)


def generate_skip_reveal(question: str, chunk_ids: list[int]) -> str:
    context = "\n\n---\n\n".join(kb_chunks[i] for i in chunk_ids)

    prompt = (
        "The student skipped the question.\n\n"
        f"Context:\n{context}\n\n"
        f"Question:\n{question}\n\n"
        "Give:\n"
        "- a warm response\n"
        "- the correct answer\n"
        "- a short explanation\n"
        "- encouragement"
    )

    response = client.chat.completions.create(
        model=CHAT_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=200,
    )
    return response.choices[0].message.content.strip()


def advance_to_next_question():
    prev_qs = session.get("prev_questions", [])
    prev_qs.append(session.get("question", ""))
    session["prev_questions"] = prev_qs[-10:]

    chunk_idx = pick_question_chunk()
    question  = generate_question(chunk_idx)
    chunk_ids = retrieve_indices(question)
    q_num     = session.get("q_number", 1) + 1

    session["question"]            = question
    session["question_chunk_ids"]  = chunk_ids
    session["q_number"]            = q_num
    session["attempt_count"]       = 0
    session["conversation"]        = []
    session.modified               = True

    return question, chunk_ids, q_num


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def home():
    index_path = os.path.join(app.static_folder, "index.html")
    if not os.path.exists(index_path):
        return (
            "<h2>Frontend not built.</h2>"
            "<p>Run: <code>cd frontend &amp;&amp; npm install &amp;&amp; npm run build</code></p>",
            503,
        )
    return send_from_directory(app.static_folder, "index.html")


@app.route("/start", methods=["POST"])
def start():
    if kb_error:
        return jsonify({"error": kb_error}), 503
    if kb_index is None:
        return jsonify({"error": "Knowledge base not ready"}), 503

    session.clear()

    try:
        chunk_idx = pick_question_chunk()
        question  = generate_question(chunk_idx)
        chunk_ids = retrieve_indices(question)
    except Exception as exc:
        return jsonify({"error": f"Could not generate first question: {exc}"}), 500

    session["question"]           = question
    session["question_chunk_ids"] = chunk_ids
    session["q_number"]           = 1
    session["attempt_count"]      = 0
    session["conversation"]       = []

    return jsonify({"question": question, "q_number": 1})


@app.route("/attempt", methods=["POST"])
def attempt():
    if kb_error:
        return jsonify({"error": kb_error}), 503
    if kb_index is None:
        return jsonify({"error": "Knowledge base not ready"}), 503

    data        = request.get_json(silent=True) or {}
    user_answer = (data.get("answer") or "").strip()
    question    = session.get("question")

    if not question:
        return jsonify({"error": "No active question"}), 400

    chunk_ids    = session.get("question_chunk_ids", [])
    conversation = list(session.get("conversation", []))

    if user_answer:
        conversation.append({"role": "student", "text": user_answer})

    attempt_num              = session.get("attempt_count", 0) + 1
    session["attempt_count"] = attempt_num
    is_skip                  = not user_answer

    try:
        if is_skip:
            tutor_msg  = generate_skip_reveal(question, chunk_ids)
            is_correct = False
            is_done    = True
        else:
            is_final   = attempt_num >= MAX_ATTEMPTS
            result     = evaluate_attempt(
                question, user_answer, chunk_ids,
                conversation, attempt_num, is_final
            )
            is_correct = result["is_correct"]
            tutor_msg  = result["message"]
            is_done    = is_correct or is_final

    except Exception as exc:
        return jsonify({"error": f"AI error: {exc}"}), 500

    conversation.append({"role": "tutor", "text": tutor_msg})
    session["conversation"] = conversation[-6:]
    session.modified        = True

    if is_done:
        try:
            next_q, _, next_num = advance_to_next_question()
        except Exception as exc:
            return jsonify({"error": f"Could not generate next question: {exc}"}), 500

        return jsonify({
            "type":         "correct" if is_correct else "reveal",
            "tutor_message": tutor_msg,
            "next_question": next_q,
            "q_number":      next_num,
        })

    return jsonify({
        "type":              "hint",
        "tutor_message":     tutor_msg,
        "attempts_remaining": MAX_ATTEMPTS - attempt_num,
    })


# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------

build_knowledge_base()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)
