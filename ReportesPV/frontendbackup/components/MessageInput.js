import { useState } from "react";

export default function MessageInput({ onSend, onGeneratePDF }) {
  const [inputText, setInputText] = useState("");

  const handleSubmit = (e) => {
    e.preventDefault();
    if (inputText.trim()) {
      onSend(inputText.trim());
      setInputText("");
    }
  };

  return (
    <div style={{
      display: "flex",
      flexDirection: "column",
      gap: "0.5rem"
    }}>
      <form onSubmit={handleSubmit} style={{
        display: "flex",
        gap: "0.5rem",
        alignItems: "center"
      }}>
        <button
          type="button"
          onClick={onGeneratePDF}
          style={{
            padding: "0.6rem",
            borderRadius: "12px",
            border: "1px solid #444",
            background: "transparent",
            color: "#fff",
            cursor: "pointer",
            fontSize: "1.2rem",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            width: "40px",
            height: "40px"
          }}
          title="Generar PDF"
        >
          📄
        </button>
        
        <input
          type="text"
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          placeholder="Escribe tu mensaje..."
          style={{
            flex: 1,
            padding: "0.75rem 1rem",
            borderRadius: "20px",
            border: "1px solid #444",
            backgroundColor: "#1a1a1f",
            color: "#fff",
            fontSize: "0.95rem",
            outline: "none"
          }}
        />
        
        <button
          type="submit"
          style={{
            padding: "0.75rem 1.5rem",
            borderRadius: "20px",
            border: "none",
            background: "linear-gradient(90deg, #10a37f, #00b18a)",
            color: "#fff",
            cursor: "pointer",
            fontWeight: "500",
            fontSize: "0.95rem"
          }}
        >
          Enviar
        </button>
      </form>
    </div>
  );
}
