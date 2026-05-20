export default function Message({ msg }) {
  if (msg.thinking) {
    return (
      <div className="bubble-wrap tutor">
        <div className="thinking">
          <span /><span /><span />
        </div>
      </div>
    );
  }

  const isStudent = msg.role === "student";
  const typeClass = isStudent ? "" : (msg.type || "tutor");

  return (
    <div className={`bubble-wrap ${isStudent ? "student" : "tutor"}`}>
      <div className={`bubble ${isStudent ? "student" : typeClass}`}>
        {msg.text}
      </div>
    </div>
  );
}
