import { useState } from "react";

export default function Sidebar({ newChat }) {
  const [collapsed, setCollapsed] = useState(false);

  return (
    <div style={{
      width: collapsed ? "72px" : "200px",
      transition: "width 0.3s",
      backgroundColor: "#111216",
      color: "#fff",
      padding: "1rem",
      display: "flex",
      flexDirection: "column",
      gap: "1rem",
      boxShadow: "2px 0 5px rgba(0,0,0,0.2)"
    }}>
      <button
        onClick={() => setCollapsed(!collapsed)}
        style={{
          marginBottom: "1rem",
          background: "transparent",
          border: "none",
          color: "#fff",
          cursor: "pointer",
          fontSize: "1.1rem",
          fontWeight: "600"
        }}
      >
        {collapsed ? "☰" : "Plan Victoria"}
      </button>

      {!collapsed && (
        <>
          <button style={{
            background: "linear-gradient(90deg, #10a37f, #00b18a)",
            color: "#fff",
            border: "none",
            borderRadius: "8px",
            padding: "0.6rem",
            cursor: "pointer",
            fontWeight: "500",
            transition: "all 0.2s",
          }}
          onClick={newChat}
          onMouseEnter={e => e.currentTarget.style.opacity = 0.85}
          onMouseLeave={e => e.currentTarget.style.opacity = 1}
          >
            Nuevo Chat
          </button>
          <div style={{ flex: 1 }}></div>
          <div style={{ fontSize: "0.75rem", color: "#888" }}>© 2025</div>
        </>
      )}
    </div>
  );
}
