import React, { useEffect, useState } from "react";
import { api } from "./cliente";

const VERSIONES_CORPUS = [
  { valor: "CORPUS-SIM@1", etiqueta: "CORPUS-SIM@1 · Política aplicable" },
  { valor: "CORPUS-SIM@2", etiqueta: "CORPUS-SIM@2 · Glosario sin pauta" },
];

function Recomendaciones({ token, hallazgo, actualizar }) {
  const [corpusVersion, setCorpusVersion] = useState(VERSIONES_CORPUS[0].valor);
  const [recomendaciones, setRecomendaciones] = useState([]);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState("");

  async function cargar() {
    try {
      const respuesta = await api(token, `/hallazgos/${hallazgo.hallazgoId}/recomendaciones`);
      setRecomendaciones(respuesta.recomendaciones || []);
    } catch (problema) {
      setError(problema.message);
    }
  }

  useEffect(() => {
    cargar();
  }, [token, hallazgo.hallazgoId, hallazgo.version]);

  async function solicitar(evento) {
    evento.preventDefault();
    setError("");
    setCargando(true);
    try {
      await api(token, `/hallazgos/${hallazgo.hallazgoId}/recomendaciones`, {
        method: "POST",
        body: JSON.stringify({ corpusVersion }),
      });
      await cargar();
      actualizar();
    } catch (problema) {
      setError(problema.message);
      if (problema.status === 409) actualizar();
    } finally {
      setCargando(false);
    }
  }

  return (
    <section className="recomendaciones" aria-label="Recomendaciones P3">
      <h4>Recomendaciones asistidas (P3 · RAG y Gemini)</h4>
      {hallazgo.estado !== "CERRADO" && (
        <form onSubmit={solicitar} className="revision">
          <div className="campos">
            <label>
              Versión de corpus{" "}
              <select value={corpusVersion} onChange={e => setCorpusVersion(e.target.value)} disabled={cargando}>
                {VERSIONES_CORPUS.map(opcion => (
                  <option key={opcion.valor} value={opcion.valor}>{opcion.etiqueta}</option>
                ))}
              </select>
            </label>
          </div>
          <button disabled={cargando}>
            {cargando ? "Generando recomendación..." : "Solicitar recomendación"}
          </button>
        </form>
      )}
      {error && <p role="alert">Error técnico / rechazo: {error}</p>}
      {recomendaciones.length === 0 && <p>Sin recomendaciones generadas aún.</p>}
      {recomendaciones.length > 0 && (
        <ul className="registros">
          {recomendaciones.map(item => (
            <li key={item.ejecucionP3Id}>
              <strong>
                {item.estado} · {item.corpusVersion} · {item.modeloVersion}
              </strong>
              {item.motivoCodigo && <div>Motivo · <code>{item.motivoCodigo}</code></div>}
              {item.afirmaciones.length > 0 && (
                <div>
                  {item.afirmaciones.map((afirmacion, indice) => (
                    <div key={`${afirmacion.codigoAccion}-${indice}`}>
                      <div>
                        Acción · <code>{afirmacion.codigoAccion}</code> — {afirmacion.texto}
                      </div>
                      {afirmacion.citas.map((cita, idxCita) => (
                        <div key={`${cita.fragmentoId}-${idxCita}`}>
                          Cita · <code>{cita.fragmentoId}</code>: «{cita.extracto}»
                        </div>
                      ))}
                    </div>
                  ))}
                </div>
              )}
              {item.estado === "ABSTENCION" && (
                <div>Sin acciones recomendadas; verifique si la pauta citada respalda la acción.</div>
              )}
              {item.fragmentosRecuperados.length > 0 && (
                <div>
                  Fragmentos recuperados:{" "}
                  {item.fragmentosRecuperados.map(f => (
                    <span key={f.fragmentoId}>
                      <code>{f.fragmentoId}</code> («{f.textoMinimizado}»){" "}
                    </span>
                  ))}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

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
            {evaluacion && (
              <p>
                Evaluación: <code>{evaluacion.estado}</code>
                {evaluacion.riesgoPreliminar ? ` · Riesgo preliminar: ${evaluacion.riesgoPreliminar}` : ""}
              </p>
            )}
            <Recomendaciones token={token} hallazgo={hallazgo} actualizar={actualizar} />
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
