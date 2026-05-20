import { useEffect, useRef, useState } from "react";

export default function InputArea({ mode, isBusy, onSubmit, onNext }) {
  const [text, setText] = useState("");
  const textareaRef = useRef(null);

  useEffect(() => {
    if (mode === "answer" || mode === "retry") {
      textareaRef.current?.focus();
      setText("");
    }
  }, [mode]);

  function autoResize() {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = el.scrollHeight + "px";
  }

  function handleKeyDown(e) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  }

  function handleSubmit() {
    if (isBusy) return;
    onSubmit(text);
    setText("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
  }

  function handleSkip() {
    if (isBusy) return;
    onSubmit("");
  }

  if (mode === "done") {
    return (
      <div className="input-area">
        <button className="btn-next" onClick={onNext}>
          Next question →
        </button>
      </div>
    );
  }

  const placeholder =
    mode === "retry"
      ? "One more try — you can do this…"
      : "Type your answer…";

  return (
    <div className="input-area">
      <div className="input-row">
        <textarea
          ref={textareaRef}
          className="input-textarea"
          rows={1}
          placeholder={placeholder}
          value={text}
          disabled={isBusy}
          onChange={(e) => { setText(e.target.value); autoResize(); }}
          onKeyDown={handleKeyDown}
        />
        <button
          className="btn-send"
          onClick={handleSubmit}
          disabled={isBusy || !text.trim()}
        >
          Send
        </button>
      </div>
      {!isBusy && (
        <button className="skip-link" onClick={handleSkip}>
          Skip — show answer
        </button>
      )}
    </div>
  );
}
