import React, { useState } from "react";
import { api } from "./cliente";

function Resultado({ resultado }) {
  if (!resultado) return <span>Sin resultado</span>;
  return (
    <>
      <strong>{resultado.estado}</strong>
      <div>Evidencia · {resultado.evidenciaIds.join(", ") || "Sin referencias"}</div>
      <div>Cobertura · {resultado.coberturaIds.join(", ") || "Sin referencias"}</div>
    </>
  );
}

export function Reproduccion({ auditoriaId, token, actualizar }) {
  const [paquete, setPaquete] = useState(null);
  const [resultado, setResultado] = useState(null);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState("");
  const ruta = `/auditorias/${encodeURIComponent(auditoriaId)}`;

  async function exportar() {
    setOcupado(true);
    setError("");
    try {
      const datos = await api(token, `${ruta}/paquete`);
      setPaquete(datos);
      setResultado(null);
      const url = URL.createObjectURL(new Blob([JSON.stringify(datos, null, 2)], { type: "application/json" }));
      const enlace = document.createElement("a");
      enlace.href = url;
      enlace.download = `auditoria-${auditoriaId}.json`;
      enlace.click();
      setTimeout(() => URL.revokeObjectURL(url), 0);
    } catch (problema) {
      setError(problema.message);
    } finally {
      setOcupado(false);
    }
  }

  async function reproducir() {
    setOcupado(true);
    setError("");
    setResultado(null);
    try {
      const datos = await api(token, `${ruta}/reproducciones`, {
        method: "POST", body: JSON.stringify(paquete),
      });
      setResultado(datos);
      actualizar();
    } catch (problema) {
      setError(problema.message);
    } finally {
      setOcupado(false);
    }
  }

  return (
    <section className="panel" aria-labelledby="titulo-reproduccion">
      <h2 id="titulo-reproduccion">Reproducción desde el snapshot</h2>
      <div className="campos">
        <button type="button" onClick={exportar} disabled={ocupado}>Exportar paquete JSON</button>
        <button type="button" onClick={reproducir} disabled={ocupado || !paquete}>Reproducir paquete exportado</button>
      </div>
      {paquete?.expiraEn && <p>Paquete disponible hasta <time dateTime={paquete.expiraEn}>{paquete.expiraEn}</time></p>}
      {error && <p role="alert">{error}</p>}
      {resultado && (
        <>
          <p role="status">{resultado.coincide ? "Coinciden estados y referencias." : "Se encontraron diferencias."}</p>
          <div className="tabla">
            <table aria-label="Comparación de la reproducción">
              <thead><tr><th>Evento y regla</th><th>Original</th><th>Reproducido</th></tr></thead>
              <tbody>
                {resultado.comparaciones.map(fila => (
                  <tr key={`${fila.eventoId}:${fila.idRN}`}>
                    <th scope="row">{fila.eventoId} · {fila.idRN}</th>
                    <td><Resultado resultado={fila.original} /></td>
                    <td><Resultado resultado={fila.reproducido} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
