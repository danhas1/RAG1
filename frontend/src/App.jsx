import { useEffect, useRef, useState } from "react";
import InputArea from "./components/InputArea.jsx";
import Message from "./components/Message.jsx";

const MAX_ATTEMPTS = 3;

export default function App() {
  const [phase, setPhase] = useState("loading"); // loading | study | error
  const [errorMsg, setErrorMsg] = useState("");
  const [dark, setDark] = useState(true);

  const [question, setQuestion] = useState("");
  const [qNumber, setQNumber] = useState(1);
  const [messages, setMessages] = useState([]);
  const [attemptsUsed, setAttemptsUsed] = useState(0);
  const [inputMode, setInputMode] = useState("answer"); // answer | retry | done
  const [isBusy, setIsBusy] = useState(false);

  const [pendingQuestion, setPendingQuestion] = useState(null);
  const [pendingQNum, setPendingQNum] = useState(null);

  const bottomRef = useRef(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    startSession();
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isBusy]);

  async function startSession() {
    setPhase("loading");
    setMessages([]);
    setAttemptsUsed(0);
    setInputMode("answer");

    try {
      const res = await fetch("/start", { method: "POST" });
      const data = await res.json();

      if (!res.ok || data.error) {
        setErrorMsg(data.error || "Server error");
        setPhase("error");
        return;
      }

      setQuestion(data.question);
      setQNumber(data.q_number);
      setPhase("study");
    } catch (err) {
      setErrorMsg("Could not connect to the server.");
      setPhase("error");
    }
  }

  async function submitAttempt(answer) {
    if (isBusy) return;
    setIsBusy(true);

    const isSkip = !answer.trim();

    if (!isSkip) {
      setMessages((prev) => [
        ...prev,
        { role: "student", text: answer.trim() },
      ]);
    }

    setMessages((prev) => [...prev, { role: "tutor", thinking: true }]);

    try {
      const res = await fetch("/attempt", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ answer: answer.trim() }),
      });

      const data = await res.json();

      setMessages((prev) => prev.filter((m) => !m.thinking));

      if (!res.ok || data.error) {
        setMessages((prev) => [
          ...prev,
          { role: "tutor", type: "error", text: data.error || "Server error" },
        ]);
        setIsBusy(false);
        return;
      }

      setMessages((prev) => [
        ...prev,
        { role: "tutor", type: data.type, text: data.tutor_message },
      ]);

      if (data.type === "hint") {
        const used = attemptsUsed + 1;
        setAttemptsUsed(used);
        setInputMode(used >= MAX_ATTEMPTS - 1 ? "retry" : "answer");
      } else {
        setPendingQuestion(data.next_question);
        setPendingQNum(data.q_number);
        setInputMode("done");
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev.filter((m) => !m.thinking),
        { role: "tutor", type: "error", text: "Network error. Try again." },
      ]);
    }

    setIsBusy(false);
  }

  function loadNextQuestion() {
    setQuestion(pendingQuestion);
    setQNumber(pendingQNum);
    setMessages([]);
    setAttemptsUsed(0);
    setInputMode("answer");
    setPendingQuestion(null);
    setPendingQNum(null);
  }

  if (phase === "loading") {
    return (
      <div className="screen-center">
        <div className="spinner" />
        <p className="loading-text">Loading knowledge base&hellip;</p>
      </div>
    );
  }

  if (phase === "error") {
    return (
      <div className="screen-center">
        <p className="error-text">{errorMsg}</p>
        <button className="btn-primary" onClick={startSession}>
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="layout">
      <header className="header">
        <span className="header-title">Memorization Coach</span>
        <button
          className="theme-toggle"
          onClick={() => setDark((d) => !d)}
          aria-label="Toggle theme"
        >
          {dark ? "☀" : "☽"}
        </button>
      </header>

      <div className="question-card">
        <div className="question-meta">Question {qNumber}</div>
        <div className="question-text">{question}</div>
        <div className="attempt-dots">
          {Array.from({ length: MAX_ATTEMPTS }).map((_, i) => (
            <span
              key={i}
              className={`dot ${i < attemptsUsed ? "dot-used" : ""}`}
            />
          ))}
        </div>
      </div>

      <div className="messages">
        {messages.map((msg, idx) => (
          <Message key={idx} msg={msg} />
        ))}
        <div ref={bottomRef} />
      </div>

      <InputArea
        mode={inputMode}
        isBusy={isBusy}
        onSubmit={submitAttempt}
        onNext={loadNextQuestion}
      />
    </div>
  );
}
