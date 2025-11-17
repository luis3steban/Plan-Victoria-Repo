import { useState } from "react";

/**
 * Sidebar: Session management sidebar with Neo4j integration
 * - Create new sessions
 * - Load existing sessions
 * - Session history
 */

export default function Sidebar({
  sessions,
  currentSession,
  onNewSession,
  onLoadSession,
  onDeleteSession,
  isLoading
}) {
  const [isCollapsed, setIsCollapsed] = useState(false);

  const formatDate = (dateString) => {
    const date = new Date(dateString);
    return date.toLocaleDateString('es-ES', {
      day: 'numeric',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit'
    });
  };

  const getSessionPreview = (session) => {
    if (!session.messages || session.messages.length === 0) {
      return "Sin mensajes";
    }
    
    const lastMessage = session.messages[session.messages.length - 1];
    const preview = lastMessage.content.slice(0, 50);
    return preview + (lastMessage.content.length > 50 ? "..." : "");
  };

  return (
    <div style={{
      width: isCollapsed ? "60px" : "300px",
      background: "#1a1a1f",
      borderRight: "1px solid #333",
      display: "flex",
      flexDirection: "column",
      transition: "width 0.3s ease",
      height: "100vh",
      color: "#fff"
    }}>
      <div style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        padding: "16px",
        background: "#111216",
        borderBottom: "1px solid #333"
      }}>
        <button 
          style={{
            background: "none",
            border: "1px solid #444",
            borderRadius: "6px",
            width: "32px",
            height: "32px",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            cursor: "pointer",
            fontSize: "14px",
            color: "#888",
            transition: "all 0.2s"
          }}
          onClick={() => setIsCollapsed(!isCollapsed)}
          title={isCollapsed ? "Expandir sidebar" : "Colapsar sidebar"}
        >
          {isCollapsed ? '→' : '←'}
        </button>
        
        {!isCollapsed && (
          <>
            <h3 style={{ margin: 0, fontSize: "16px", fontWeight: "600", color: "#fff" }}>Sesiones</h3>
            <button 
              style={{
                background: "#10a37f",
                color: "white",
                border: "none",
                borderRadius: "6px",
                width: "32px",
                height: "32px",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                cursor: "pointer",
                fontSize: "18px",
                fontWeight: "bold",
                transition: "background-color 0.2s"
              }}
              onClick={onNewSession}
              title="Nueva conversación"
            >
              +
            </button>
          </>
        )}
      </div>

      {!isCollapsed && (
        <div style={{ flex: 1, display: "flex", flexDirection: "column", overflow: "hidden" }}>
          {isLoading ? (
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: "40px 20px", color: "#666" }}>
              <div style={{
                width: "24px",
                height: "24px",
                border: "2px solid #444",
                borderTop: "2px solid #10a37f",
                borderRadius: "50%",
                animation: "spin 1s linear infinite",
                marginBottom: "12px"
              }}></div>
              <span>Cargando sesiones...</span>
            </div>
          ) : (
            <>
              <div style={{ flex: 1, overflowY: "auto", padding: "8px" }}>
                {sessions.length === 0 ? (
                  <div style={{ textAlign: "center", padding: "40px 20px", color: "#666" }}>
                    <div style={{ fontSize: "48px", marginBottom: "16px", opacity: "0.5" }}>💬</div>
                    <p style={{ margin: "0 0 8px 0", fontWeight: "500" }}>No hay conversaciones</p>
                    <small style={{ fontSize: "12px", opacity: "0.7" }}>Crea tu primera conversación</small>
                  </div>
                ) : (
                  sessions.map((session) => (
                    <div
                      key={session.id}
                      style={{
                        background: currentSession?.id === session.id ? "#2a2a2f" : "#1a1a1f",
                        border: currentSession?.id === session.id ? "1px solid #10a37f" : "1px solid #333",
                        borderRadius: "8px",
                        padding: "12px",
                        marginBottom: "8px",
                        cursor: "pointer",
                        transition: "all 0.2s",
                        position: "relative"
                      }}
                      onClick={() => onLoadSession(session.id)}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "8px" }}>
                        <div style={{ fontWeight: "500", color: "#fff", fontSize: "14px", flex: 1, marginRight: "8px" }}>
                          {session.title || "Sin título"}
                        </div>
                        <div style={{ fontSize: "11px", color: "#999", whiteSpace: "nowrap" }}>
                          {formatDate(session.created_at || session.createdAt)}
                        </div>
                      </div>
                      <div style={{ fontSize: "12px", color: "#666", lineHeight: "1.3", marginBottom: "8px",
                                   display: "-webkit-box", WebkitLineClamp: "2", WebkitBoxOrient: "vertical", overflow: "hidden" }}>
                        {getSessionPreview(session)}
                      </div>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span style={{ fontSize: "11px", color: "#999" }}>
                          {session.messages?.length || 0} mensajes
                        </span>
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            if (window.confirm("¿Estás seguro de que quieres eliminar esta conversación?")) {
                              onDeleteSession(session.id);
                            }
                          }}
                          style={{
                            background: "none",
                            border: "none",
                            color: "#ff6b6b",
                            cursor: "pointer",
                            fontSize: "12px",
                            padding: "4px 8px",
                            borderRadius: "4px",
                            transition: "background-color 0.2s"
                          }}
                          onMouseOver={(e) => e.target.style.backgroundColor = "#ff6b6b20"}
                          onMouseOut={(e) => e.target.style.backgroundColor = "transparent"}
                          title="Eliminar conversación"
                        >
                          Eliminar
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
              
              <div style={{ padding: "16px", borderTop: "1px solid #333", background: "#111216" }}>
                <div style={{ fontSize: "12px", color: "#666", marginBottom: "8px" }}>
                  <strong>Sesiones activas:</strong> {sessions.length}
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "6px", fontSize: "11px", color: "#666", 
                             background: "#1a1a1f", padding: "4px 8px", borderRadius: "4px" }}>
                  <span style={{ fontSize: "12px" }}>🔄</span>
                  Neo4j
                </div>
              </div>
            </>
          )}
        </div>
      )}

      <style jsx>{`
        @keyframes spin {
          0% { transform: rotate(0deg); }
          100% { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  );
}
