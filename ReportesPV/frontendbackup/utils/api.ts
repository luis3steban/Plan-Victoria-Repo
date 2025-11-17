export async function sendMessage(message: string, showRaw = false) {
  const res = await fetch("http://localhost:8000/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, show_raw: showRaw }),
  });
  return res.json();
}

export async function generatePDF() {
  const res = await fetch("http://localhost:8000/generate_pdf", {
    method: "POST",
  });
  return res.json();
}
