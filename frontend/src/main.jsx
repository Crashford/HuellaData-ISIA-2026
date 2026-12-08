import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import { Auditoria } from "./Auditoria";
import { api } from "./cliente";
import "./estilos.css";

function App() {
  const [sesion, setSesion] = useState(null);
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(false);

  async function autenticar(evento) {
    evento.preventDefault();
    const token = new FormData(evento.currentTarget).get("token").trim();
    setCargando(true);
    setError("");
    try {
      setSesion({ ...await api(token, "/sesion"), token });
    } catch (problema) {
      setError(problema.message);
    } finally {
      setCargando(false);
    }
  }

  return (
    <>
      <header className="barra">
        <span className="marca">HuellaData</span>
        {sesion && (
          <div className="sesion">
            <span>{sesion.orgId} · {sesion.rol}</span>
            <button type="button" className="secundario" onClick={() => setSesion(null)}>Cerrar sesión</button>
          </div>
        )}
      </header>
      <main>
        {sesion ? <Auditoria token={sesion.token} /> : (
          <section className="panel acceso" aria-labelledby="titulo-acceso">
            <h1 id="titulo-acceso">Acceso de auditoría</h1>
            <form onSubmit={autenticar}>
              <label>Token de sesión <input type="password" name="token" autoComplete="off" required /></label>
              <button disabled={cargando}>Iniciar sesión</button>
            </form>
            {error && <p role="alert">{error}</p>}
          </section>
        )}
      </main>
    </>
  );
}

createRoot(document.getElementById("root")).render(<App />);
