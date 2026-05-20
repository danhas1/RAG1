# RAG Study Tutor

A Flask web app that turns your study material into an interactive memorization coach.  
Drop your notes (TXT or PDF) into the `/data` folder, and the app will quiz you on them using active recall exercises powered by OpenAI and FAISS.

---

## Features

- Loads TXT and PDF study files automatically at startup
- Chunks and embeds content using OpenAI embeddings
- Retrieves relevant passages using FAISS (cosine similarity)
- Generates active recall exercises — fill in the blank, continue the sentence, recall the next event
- Gives hints on wrong answers instead of just grading
- Reveals the answer after 3 failed attempts
- React chat-style UI with dark/light mode

---

## Technologies

- **Flask** — backend and API
- **FAISS** — vector similarity search
- **OpenAI** — embeddings (`text-embedding-3-small`) and chat (`gpt-4.1-mini`)
- **pdfplumber** — PDF text extraction
- **React + Vite** — frontend (served as static files by Flask)

---

## Project Structure

```
├── app.py              # Flask app — API routes + serves the frontend
├── data/               # Place your .txt and .pdf study files here
├── frontend/           # React source code
│   └── src/
│       ├── App.jsx
│       ├── App.css
│       └── components/
├── requirements.txt
├── Dockerfile
└── .env
```

---

## How It Works

1. At startup, all `.txt` and `.pdf` files in `/data` are loaded and combined
2. The text is split into overlapping chunks (300 words, 50-word overlap)
3. Each chunk is embedded using OpenAI's embedding model
4. Embeddings are indexed in FAISS for fast retrieval
5. For each question, the most relevant chunks are retrieved and sent to the LLM
6. The LLM generates a memorization exercise grounded only in the retrieved text
7. Student answers are evaluated against the same retrieved context

---

## Running Locally

**1. Install Python dependencies**
```bash
pip install -r requirements.txt
```

**2. Create a `.env` file**
```
OPENAI_API_KEY=sk-...
SECRET_KEY=any-random-string
```

**3. Build the frontend** *(one-time)*
```bash
cd frontend && npm install && npm run build && cd ..
```

**4. Run the app**
```bash
python app.py
```

Open [http://localhost:5000](http://localhost:5000)

---

## Docker

```bash
docker build -t rag-tutor .
docker run --env-file .env -p 5000:5000 rag-tutor
```

---

## Notes

- Place any `.txt` or `.pdf` files inside the `/data` folder before starting the app
- The knowledge base is built automatically at startup — no configuration needed
- To update the study material, replace the files in `/data` and restart the app
