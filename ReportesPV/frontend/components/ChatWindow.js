import { useRef, useEffect } from "react";
import MessageInput from "./MessageInput";

/**
 * Props:
 *  - messages: array of { role, content }
 *  - onSend(text): function to send text
 *  - onGeneratePDF(): function to trigger PDF
 *  - isTyping: optional boolean
 */
export default function ChatWindow({ messages = [], onSend, onGeneratePDF, isTyping = false }) {
  const messagesEndRef = useRef();
  const messagesContainerRef = useRef();

  // Auto-scroll to bottom only when new messages are added
  useEffect(() => {
    if (messages.length > 0) {
      messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages.length]);

  return (
    <div style={{
      display: "flex",
      flexDirection: "column",
      height: "100vh",
      padding: "1rem",
      justifyContent: "space-between",
      overflow: "hidden"
    }}>
      {/* Messages container with proper scrolling */}
      <div
        ref={messagesContainerRef}
        className="custom-scrollbar"
        style={{
          flex: 1,
          overflowY: "auto",
          display: "flex",
          flexDirection: "column",
          gap: "0.6rem",
          paddingBottom: "1rem",
          maxHeight: "calc(100vh - 120px)" // Reserve space for input
        }}
      >
        {messages.map((msg, i) => (
          <div
            key={i}
            style={{
              alignSelf: msg.role === "user" ? "flex-end" : "flex-start",
              background: msg.role === "user" ? "linear-gradient(90deg, #10a37f, #00b18a)" : "#1a1a1f",
              padding: "0.85rem 1.2rem",
              borderRadius: "20px",
              maxWidth: "82%",
              color: "#fff",
              boxShadow: "0 1px 3px rgba(0,0,0,0.2)",
              wordBreak: "break-word",
              transition: "all 0.15s",
              whiteSpace: "pre-wrap",
            }}
          >
            {msg.content}
          </div>
        ))}

        {isTyping && !messages.some(m => m.role === "bot" && m.content === "escribiendo...") && (
          <div style={{
            alignSelf: "flex-start",
            background: "#1a1a1f",
            padding: "0.85rem 1.2rem",
            borderRadius: "20px",
            maxWidth: "82%",
            color: "#fff",
            boxShadow: "0 1px 3px rgba(0,0,0,0.2)"
          }}>
            escribiendo...
          </div>
        )}

        {/* Scroll anchor - only for auto-scroll, doesn't affect manual scrolling */}
        <div ref={messagesEndRef} style={{ height: "1px" }} />
      </div>

      {/* Input stays at bottom */}
      <MessageInput onSend={onSend} onGeneratePDF={onGeneratePDF} />
    </div>
  );
}
