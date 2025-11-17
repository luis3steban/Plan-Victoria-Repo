// pages/index.jsx
import { useState } from "react";
import Sidebar from "../components/Sidebar";
import ChatWindow from "../components/ChatWindow";
import PdfModal from "../components/PdfModal";

/**
 * Home: chat frontend that formats MCP responses into rich, user-facing text.
 * - Keeps layout/dimensions as requested.
 * - Formats raw MCP results (items/results) into a detailed readable report similar to the CLI agent.
 */

export default function Home() {
  const [messages, setMessages] = useState([]);
  const [pdfPath, setPdfPath] = useState(null);
  const [isTyping, setIsTyping] = useState(false);

  // Always store messages as { role, content }
  const addMessageToList = (msg) => {
    const m = typeof msg === "string" ? { role: "user", content: msg } : msg;
    setMessages((prev) => [...prev, m]);
  };

  // Replace the first "escribiendo..." occurrence with a real bot message
  const replaceTypingWith = (newContent) => {
    setMessages((prev) => {
      let replaced = false;
      const out = prev.map((m) => {
        if (!replaced && m.role === "bot" && m.content === "escribiendo...") {
          replaced = true;
          return { role: "bot", content: newContent };
        }
        return m;
      });
      if (!replaced) out.push({ role: "bot", content: newContent });
      return out;
    });
  };

  // Utility: get text value from field answer(s)
  const answerToString = (ans) => {
    if (ans == null) return "";
    if (Array.isArray(ans)) return ans.join(", ");
    return String(ans);
  };

  // Main formatting: transform an array of survey items into rich readable Spanish text
  const formatSurveysDetail = (items) => {
    if (!Array.isArray(items) || items.length === 0) return "No hay encuestas para mostrar.";

    // Metrics
    const scores = items
      .map((it) => (typeof it.totalScore === "number" ? it.totalScore : null))
      .filter((s) => s !== null && !isNaN(s));
    const avgScore = scores.length ? Math.round((scores.reduce((a, b) => a + b, 0) / scores.length) * 10) / 10 : null;
    const maxScore = scores.length ? Math.max(...scores) : null;
    const minScore = scores.length ? Math.min(...scores) : null;

    // Months / years present
    const monthsSet = new Set();
    const yearsSet = new Set();
    items.forEach((it) => {
      if (it.month != null) monthsSet.add(it.month);
      if (it.year != null) yearsSet.add(it.year);
    });
    const months = Array.from(monthsSet).sort((a,b)=>a-b);
    const years = Array.from(yearsSet).sort((a,b)=>a-b);

    // product counts, planometria, pop, navigation, boxes, observations
    const productCounts = {};
    const popCounts = {};
    let planometria_ok = 0;
    let planometria_not = 0;
    let navigation_yes = 0;
    let navigation_no = 0;
    const boxes = [];
    const observations = [];

    const pushProduct = (p) => {
      if (!p) return;
      productCounts[p] = (productCounts[p] || 0) + 1;
    };
    const pushPop = (p) => {
      if (!p) return;
      popCounts[p] = (popCounts[p] || 0) + 1;
    };

    items.forEach((it) => {
      const fields = Array.isArray(it.fields) ? it.fields : [];
      fields.forEach((f) => {
        const q = (f.question || "").toLowerCase();
        const ans = f.answer;

        // Productos
        if (q.includes("marque los productos") || q.includes("productos") || q.includes("producto")) {
          if (Array.isArray(ans)) {
            ans.forEach((p) => pushProduct(String(p).trim()));
          } else if (typeof ans === "string") {
            // split by common separators
            const parts = ans.split(/,|\||;| y /).map(s => s.trim()).filter(Boolean);
            parts.forEach((p) => pushProduct(p));
          }
        }

        // Planometria
        if (q.includes("planometria") || q.includes("planometría")) {
          const text = answerToString(ans).toLowerCase();
          if (text.includes("correct") || text.includes("correcta") || text.includes("si") || text.includes("sí")) planometria_ok += 1;
          else planometria_not += 1;
        }

        // POP
        if (q.includes("pop") || q.includes("afiche") || q.includes("sticker") || q.includes("papel")) {
          if (Array.isArray(ans)) ans.forEach((p) => pushPop(String(p).trim()));
          else pushPop(String(ans));
        }

        // Navegación
        if (q.includes("navegaci") || q.includes("navegación")) {
          const text = answerToString(ans).toLowerCase();
          if (["si","sí","yes","true","1"].includes(text.trim())) navigation_yes += 1;
          else navigation_no += 1;
        }

        // Cajones / boxes
        if (q.includes("cajon") || q.includes("cajó") || q.includes("cajones") || q.includes("cajón")) {
          // try to parse numeric
          if (Array.isArray(ans) && ans.length) {
            const v = parseInt(String(ans[0]).replace(/\D/g, ""), 10);
            if (!isNaN(v)) boxes.push(v);
          } else if (typeof ans === "number") {
            boxes.push(ans);
          } else if (typeof ans === "string") {
            const v = parseInt(ans.replace(/\D/g, ""), 10);
            if (!isNaN(v)) boxes.push(v);
          }
        }

        // Observaciones
        if (q.includes("observ") || q.includes("observaciones") || q.includes("coment")) {
          const t = answerToString(ans).trim();
          if (t) {
            observations.push(t);
          }
        }
      });
    });

    // Top products and pop
    const topProducts = Object.entries(productCounts).sort((a,b)=>b[1]-a[1]).slice(0,8);
    const topPop = Object.entries(popCounts).sort((a,b)=>b[1]-a[1]).slice(0,6);

    // average boxes
    const avgBoxes = boxes.length ? Math.round((boxes.reduce((a,b)=>a+b,0)/boxes.length)*10)/10 : null;

    // Build textual output
    const lines = [];
    lines.push(`He encontrado ${items.length} encuesta(s) que coinciden con la búsqueda.`);
    if (scores.length) {
      lines.push(`Resumen de puntuaciones: promedio ${avgScore}, máximo ${maxScore}, mínimo ${minScore}.`);
    } else {
      lines.push("No hay 'totalScore' numérico en estas encuestas (vacíos o nulos).");
    }

    if (months.length || years.length) {
      const parts = [];
      if (months.length) parts.push("mes(es) " + months.join(", "));
      if (years.length) parts.push("año(s) " + years.join(", "));
      lines.push("Periodo cubierto: " + parts.join("; ") + ".");
    }

    if (topProducts.length) {
      const prodStr = topProducts.map(([p,c])=>`${p} (${c})`).join(", ");
      lines.push(`Productos más frecuentes en las exhibiciones: ${prodStr}.`);
    }

    if (planometria_ok + planometria_not > 0) {
      lines.push(`Planometría: ${planometria_ok} correcta(s), ${planometria_not} no/cambia/no informado.`);
    }
    if (topPop.length) {
      const popStr = topPop.map(([p,c])=>`${p} (${c})`).join(", ");
      lines.push(`Material POP más frecuente: ${popStr}.`);
    }

    if (navigation_yes + navigation_no > 0) {
      lines.push(`Navegación implementada en ${navigation_yes} encuestas; No en ${navigation_no}.`);
    }

    if (avgBoxes !== null) {
      lines.push(`Promedio aproximado de 'cajones' reportados: ${avgBoxes} (muestra).`);
    }

    if (observations.length) {
      lines.push("Ejemplos de observaciones (muestra):");
      observations.slice(0,3).forEach(obs => {
        const preview = obs.length > 220 ? obs.slice(0,217) + "..." : obs;
        lines.push(`  - ${preview}`);
      });
    }

    // Detail of first (most relevant) result
    const first = items[0];
    const first_name = first.name_customer || first.name || first.customer || "—";
    const first_score = (typeof first.totalScore === "number") ? first.totalScore : (first.total_score || "—");
    const first_date = first.date || first.created || "—";
    lines.push("");
    lines.push(`Detalle del primer resultado (más relevante): ${first_name} — totalScore: ${first_score} — fecha: ${first_date}`);

    // Key fields from 'first' (up to 12)
    const keyFields = [];
    const fFields = Array.isArray(first.fields) ? first.fields.slice(0,12) : [];
    fFields.forEach((f) => {
      const q = f.question || "(sin pregunta)";
      const a = answerToString(f.answer);
      const aStr = a.length > 120 ? a.slice(0,117) + "..." : a;
      keyFields.push(`  • ${q}: ${aStr}`);
    });
    if (keyFields.length) {
      lines.push("Principales valores del primer resultado:");
      lines.push(...keyFields);
    }

    lines.push("");
    lines.push("Si quieres: puedo mostrar el JSON bruto, filtrar por 'totalScore > 80', 'productos que contengan SENSODYNE', o devolver solo la mejor (limit 1).");

    return lines.join("\n");
  };

  // Generic auto formatter when API returns raw JSON (not structured)
  const buildAutoFormatted = (data) => {
    // If data has items/results array
    let items = null;
    if (!data) return "Respuesta vacía.";
    if (Array.isArray(data)) items = data;
    else if (data.results && Array.isArray(data.results)) items = data.results;
    else if (data.items && Array.isArray(data.items)) items = data.items;
    else if (data.mcp_result && data.mcp_result.items && Array.isArray(data.mcp_result.items)) items = data.mcp_result.items;
    else {
      // try to find first array value
      for (const k of Object.keys(data)) {
        if (Array.isArray(data[k])) {
          items = data[k];
          break;
        }
      }
    }

    if (items) {
      // format as surveys detail
      return formatSurveysDetail(items);
    }

    // fallback: pretty JSON snippet (limited)
    try {
      const s = JSON.stringify(data, null, 2);
      if (s.length > 2000) return s.slice(0, 2000) + "\n...[truncated]";
      return s;
    } catch {
      return "Respuesta recibida (sin formato).";
    }
  };

  // Send message to backend
  const handleSendMessage = async (text) => {
    if (!text || !text.trim()) return;

    // If user pressed new conversation token
    if (text === "__new_conversation__") {
      setMessages([]);
      addMessageToList({ role: "bot", content: "Nueva conversación iniciada." });
      return;
    }

    // append user message and typing placeholder
    addMessageToList({ role: "user", content: text });
    addMessageToList({ role: "bot", content: "escribiendo..." });
    setIsTyping(true);

    try {
      const res = await fetch("http://localhost:8000/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, show_raw: false }),
      });

      if (!res.ok) {
        replaceTypingWith(`Error servidor: ${res.status}`);
        setIsTyping(false);
        return;
      }

      const data = await res.json();

      // Priority: conversational_agent -> structured -> conversational (friendly) -> conversational -> raw array formatting
      let friendlyText = "";

      if (data.conversational_agent) {
        // Use the exact conversational text from the API (same as CLI output)
        friendlyText = data.conversational_agent;
      } else if (data.structured) {
        // If backend already returned a structured object (title/executive_summary/top_results...), build text
        // Expecting fields like: { title, executive_summary, bullets, top_results, recommendations, notes }
        const s = data.structured;
        const parts = [];
        if (s.title) parts.push(s.title);
        if (s.executive_summary) {
          parts.push("\nResumen ejecutivo");
          parts.push(s.executive_summary);
        }
        if (s.bullets && s.bullets.length) {
          parts.push("\nLo más relevante:");
          s.bullets.forEach(b => parts.push(`• ${b}`));
        }
        if (s.top_results && s.top_results.length) {
          parts.push(`\nResultados (Top ${s.top_results.length}):`);
          s.top_results.forEach((r, idx) => {
            const name = r.name || r.customer || "—";
            const score = (r.score !== undefined && r.score !== null) ? ` — score: ${r.score}` : "";
            const date = r.date ? ` — fecha: ${r.date}` : "";
            parts.push(`${idx + 1}. ${name}${score}${date}`);
          });
        }
        if (s.recommendations && s.recommendations.length) {
          parts.push("\nRecomendaciones:");
          s.recommendations.forEach(r => parts.push(`• ${r}`));
        }
        if (s.notes) {
          parts.push("\nNotas:");
          parts.push(s.notes);
        }
        friendlyText = parts.join("\n");
      } else if (data.conversational_friendly) {
        friendlyText = data.conversational_friendly;
      } else if (data.conversational) {
        friendlyText = data.conversational;
      } else {
        // raw handling: detect items/results arrays and format them
        friendlyText = buildAutoFormatted(data.raw || data || {});
      }

      // If backend also returned a file path for the PDF in same response
      if (data.file_path || data.pdf_path) {
        const publicUrl = `http://localhost:8000${data.file_path || data.pdf_path}`;
        replaceTypingWith(`${friendlyText}\n\n✅ PDF disponible: ${publicUrl}`);
        setPdfPath(publicUrl);
      } else {
        replaceTypingWith(friendlyText);
      }
    } catch (err) {
      console.error("Error calling /chat:", err);
      replaceTypingWith("Error de conexión al servidor.");
    } finally {
      setIsTyping(false);
    }
  };

  // Explicit PDF generation endpoint
  const handleGeneratePDF = async () => {
    try {
      const res = await fetch("http://localhost:8000/generate_pdf", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });

      if (!res.ok) {
        addMessageToList({ role: "bot", content: `❌ Error al generar PDF (${res.status})` });
        return;
      }
      const data = await res.json();
      if (data.file_path || data.pdf_path) {
        const url = `http://localhost:8000${data.file_path || data.pdf_path}`;
        setPdfPath(url);
        addMessageToList({ role: "bot", content: `✅ PDF generado: ${url}` });
      } else {
        addMessageToList({ role: "bot", content: "❌ No se pudo generar el PDF." });
      }
    } catch (err) {
      console.error("Error generating PDF:", err);
      addMessageToList({ role: "bot", content: "❌ Error generando PDF." });
    }
  };

  // Render UI (keeps same layout/dimensions)
  return (
    <div style={{ display: "flex", height: "100vh", width: "100%", backgroundColor: "#111216", color: "#fff" }}>
      <Sidebar
        newChat={() => {
          setMessages([]);
          addMessageToList({ role: "bot", content: "Nueva conversación iniciada." });
        }}
      />

      <div style={{ flex: 1, display: "flex", justifyContent: "center", alignItems: "stretch", overflow: "hidden" }}>
        <div style={{ flex: 1, maxWidth: "820px", display: "flex", flexDirection: "column", height: "100%" }}>
          <ChatWindow messages={messages} onSend={handleSendMessage} onGeneratePDF={handleGeneratePDF} isTyping={isTyping} />
        </div>
      </div>

      {pdfPath && <PdfModal pdfPath={pdfPath} onClose={() => setPdfPath(null)} />}
    </div>
  );
}
