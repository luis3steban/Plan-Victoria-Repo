export default function ChatMessage({ message }) {
  const isUser = message.role === "user";
  return (
    <div style={{
      alignSelf: isUser ? "flex-end" : "flex-start",
      background: isUser ? "linear-gradient(90deg, #10a37f, #00b18a)" : "#1a1a1f",
      color: "#fff",
      padding: "0.75rem 1rem",
      borderRadius: "20px",
      maxWidth: "70%",
      wordBreak: "break-word",
      fontSize: "0.95rem",
      lineHeight: "1.5",
      fontFamily: "Inter, sans-serif",
      position: "relative",
      whiteSpace: "pre-wrap", // This preserves line breaks and formatting
    }}>
      {message.content}
    </div>
  );
}
