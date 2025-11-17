import React from "react";

export default function PdfModal({ pdfPath, onClose }) {
  if (!pdfPath) return null;

  return (
    <div style={{
      position: "fixed", top: 0, left: 0, width: "100%", height: "100%",
      backgroundColor: "rgba(0,0,0,0.6)", display: "flex", justifyContent: "center", alignItems: "center",
      zIndex: 999
    }}>
      <div style={{ width: "80%", height: "90%", backgroundColor: "#fff", borderRadius: "12px", overflow: "hidden", display: "flex", flexDirection: "column" }}>
        <button style={{ alignSelf: "flex-end", padding: "1rem", background: "transparent", border: "none", fontSize: "1.5rem", cursor: "pointer" }} onClick={onClose}>×</button>
        <iframe src={pdfPath} style={{ flex: 1, border: "none" }} title="PDF"></iframe>
      </div>
    </div>
  );
}
