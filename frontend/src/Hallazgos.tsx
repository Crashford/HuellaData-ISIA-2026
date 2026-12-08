import React, { useState } from "react";
import { api } from "./cliente";

function Revision({ token, hallazgo, evaluacion, actualizar }) {
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(false);

  async function guardar(evento) {
    evento.preventDefault();
    const formulario = evento.currentTarget;
    const datos = new FormData(formulario);
    const revision = {
      versionEsperada: hallazgo.version,
      decision: datos.get("decision"),
      motivo: datos.get("motivo"),
      evidenciaIds: datos.getAll("evidencia"),
    };
    for (const campo of ["riesgoFinal", "accionPropuesta"]) {
      const valor = datos.get(campo).trim();
      if (valor) revision[campo] = valor;
    }
    setError("");
    setCargando(true);
    try {
      await api(token, `/hallazgos/${hallazgo.hallazgoId}/revisiones`, {
        method: "POST", body: JSON.stringify(revision),
      });
      formulario.reset();
      actualizar();
    } catch (problema) {
      setError(problema.message);
      if (problema.status === 409) actualizar();
    } finally {
      setCargando(false);
    }
  }

  return (
    <form onSubmit={guardar} className="revision">
      <label>Decisión <select name="decision"><option value="REVISAR">Registrar revisión</option><option value="CERRAR">Cerrar hallazgo</option></select></label>
      <label>Motivo <textarea name="motivo" required maxLength={2000} rows={2} /></label>
      <fieldset>
        <legend>Evidencia considerada</legend>
        {evaluacion.evidenciaIds.map(id => (
          <label key={id}><input type="checkbox" name="evidencia" value={id} defaultChecked /> <code>{id}</code></label>
        ))}
      </fieldset>
      <div className="campos">
        <label>Riesgo final (opcional) <input name="riesgoFinal" maxLength={2000} /></label>
        <label>Acción propuesta (opcional) <input name="accionPropuesta" maxLength={2000} /></label>
      </div>
      <button disabled={cargando}>Guardar decisión</button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}

export function Hallazgos({ token, hallazgos, evaluaciones, actualizar }) {
  const porId = new Map(evaluaciones.map(e => [e.evaluacionId, e]));
  return (
    <section className="panel" aria-labelledby="hallazgos">
      <h2 id="hallazgos">Hallazgos y revisión humana</h2>
      {hallazgos.length === 0 && <p>Sin hallazgos disponibles.</p>}
      {hallazgos.map(hallazgo => {
        const evaluacion = porId.get(hallazgo.evaluacionId);
        return (
          <article key={hallazgo.hallazgoId}>
            <h3>{evaluacion?.eventoId || hallazgo.hallazgoId} · {hallazgo.estado}</h3>
            {hallazgo.estado !== "CERRADO" && evaluacion && (
              <Revision token={token} evaluacion={evaluacion} hallazgo={hallazgo} actualizar={actualizar} />
            )}
            {hallazgo.revisiones.length > 0 && (
              <>
                <h4>Historial</h4>
                <ul className="registros">
                  {hallazgo.revisiones.map(revision => (
                    <li key={revision.revisionId}>
                      <strong>{revision.decision} · {revision.actorId} · <time>{revision.instante}</time></strong>
                      <div>Motivo · {revision.motivo}</div>
                      <div>Evidencia · {revision.evidenciaIds.join(", ")}</div>
                      {revision.riesgoFinal && <div>Riesgo final · {revision.riesgoFinal}</div>}
                      {revision.accionPropuesta && <div>Acción propuesta · {revision.accionPropuesta}</div>}
                    </li>
                  ))}
                </ul>
              </>
            )}
          </article>
        );
      })}
    </section>
  );
}
