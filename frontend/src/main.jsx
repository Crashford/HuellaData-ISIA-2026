import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";

function App() {
  const [message, setMessage] = useState("Comprobando conexión…");

  useEffect(() => {
    const controller = new AbortController();
    async function checkHealth() {
      try {
        const response = await fetch("/api/health", { signal: controller.signal });
        if (!response.ok) throw new Error("API no disponible");
        const health = await response.json();
        setMessage(health.database === "ok" ? "API y base de datos disponibles." : "Base de datos no disponible.");
      } catch {
        if (!controller.signal.aborted) setMessage("API no disponible.");
      }
    }
    checkHealth();
    return () => controller.abort();
  }, []);

  return (
    <main>
      <h1>HuellaData</h1>
      <p role="status">{message}</p>
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
