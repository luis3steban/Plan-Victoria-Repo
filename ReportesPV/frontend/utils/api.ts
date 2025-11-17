const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8001";

export async function sendMessage(sessionId: string, message: string, showRaw = false) {
  const res = await fetch(`${API_BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, show_raw: showRaw }),
  });
  
  if (!res.ok) {
    throw new Error(`HTTP error! status: ${res.status}`);
  }
  
  const data = await res.json();
  
  // Also add the message to the session
  try {
    await addMessageToSession(sessionId, message, "user");
    await addMessageToSession(sessionId, data.conversational_agent || data.response || "No response", "assistant");
  } catch (error) {
    console.error("Error adding message to session:", error);
  }
  
  return data;
}

export async function generatePDF(sessionId: string) {
  const res = await fetch(`${API_BASE}/generate_pdf`, {
    method: "POST",
  });
  
  if (!res.ok) {
    throw new Error(`HTTP error! status: ${res.status}`);
  }
  
  return res.json();
}

// Session Management API
export async function createSession(title: string = "Nueva conversación") {
  const res = await fetch(`${API_BASE}/sessions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
  
  if (!res.ok) {
    throw new Error(`HTTP error! status: ${res.status}`);
  }
  
  return res.json();
}

export async function getSessions() {
  const res = await fetch(`${API_BASE}/sessions`);
  return res.json();
}

export async function getSession(sessionId: string) {
  const res = await fetch(`${API_BASE}/sessions/${sessionId}`);
  
  if (!res.ok) {
    throw new Error(`HTTP error! status: ${res.status}`);
  }
  
  return res.json();
}

export async function updateSessionTitle(sessionId: string, title: string) {
  const res = await fetch(`${API_BASE}/sessions/${sessionId}/title`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
  
  if (!res.ok) {
    throw new Error(`HTTP error! status: ${res.status}`);
  }
  
  return res.json();
}

export async function deleteSession(sessionId: string) {
  const res = await fetch(`${API_BASE}/sessions/${sessionId}`, {
    method: "DELETE"
  });
  return res.json();
}

export async function addMessageToSession(sessionId: string, content: string, role: string = "user") {
  const res = await fetch(`${API_BASE}/sessions/${sessionId}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content, role }),
  });
  return res.json();
}
