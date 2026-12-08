import React, { useEffect, useState } from "react";
import { api, paginas } from "./cliente";
import { Hallazgos } from "./Hallazgos";
import { Reproduccion } from "./Reproduccion";

const activas = new Set(["PENDIENTE", "EN_CURSO"]);

function Solicitud({ enviar, cargando }) {
  function solicitar(evento) {
    evento.preventDefault();
    const datos = new FormData(evento.currentTarget);
    enviar({
      desde: `${datos.get("desde")}:00Z`,
      hasta: `${datos.get("hasta")}:00Z`,
      fuentes: datos.getAll("fuente"),
    });
  }

  return (
    <form onSubmit={solicitar} className="solicitud">
      <div className="campos">
        <label>Desde (UTC) <input type="datetime-local" name="desde" defaultValue="2026-11-01T00:00" required /></label>
        <label>Hasta (UTC) <input type="datetime-local" name="hasta" defaultValue="2026-11-02T00:00" required /></label>
        <fieldset>
          <legend>Fuentes sintéticas</legend>
          <label><input type="checkbox" name="fuente" value="crm" defaultChecked /> CRM</label>
          <label><input type="checkbox" name="fuente" value="documental" defaultChecked /> Documental</label>
        </fieldset>
      </div>
      <button disabled={cargando}>Solicitar auditoría</button>
    </form>
  );
}

function Resultados({ evaluaciones }) {
  return (
    <section className="panel" aria-labelledby="resultados">
      <h2 id="resultados">Evaluaciones</h2>
      {evaluaciones.length === 0 ? <p>Sin evaluaciones disponibles.</p> : (
        <div className="tabla">
          <table>
            <thead><tr><th>Evento</th><th>Regla</th><th>Estado</th><th>Motivo y referencias</th></tr></thead>
            <tbody>
              {evaluaciones.map(evaluacion => (
                <tr key={evaluacion.evaluacionId}>
                  <th scope="row">{evaluacion.eventoId}</th>
                  <td>{evaluacion.idRN}{evaluacion.versionRN && ` · v${evaluacion.versionRN}`}</td>
                  <td><span className="estado" data-estado={evaluacion.estado}>{evaluacion.estado}</span></td>
                  <td>
                    {evaluacion.motivoCodigo}
                    {evaluacion.riesgoPreliminar && <div>Riesgo preliminar · {evaluacion.riesgoPreliminar}</div>}
                    {evaluacion.evidenciaIds.length > 0 && <div>Evidencia · {evaluacion.evidenciaIds.join(", ")}</div>}
                    {evaluacion.coberturaIds.map((id, indice) => (
                      <div key={id}><a href={`#cobertura-${id}`}>Cobertura {indice + 1} <code>{id}</code></a></div>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function Cobertura({ cobertura }) {
  return (
    <section className="panel" aria-labelledby="coberturas">
      <h2 id="coberturas">Cobertura de las fuentes</h2>
      <ul className="registros">
        {cobertura.map(fila => (
          <li key={fila.coberturaId} id={`cobertura-${fila.coberturaId}`} tabIndex={-1}>
            <strong>{fila.fuenteId} · {fila.ambito} · {fila.estado}</strong>
            <div>{fila.requerido.desde} → {fila.requerido.hasta}</div>
            {fila.errorCodigo && <div>{fila.errorCodigo}</div>}
            <code>{fila.coberturaId}</code>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Trazas({ eventos, error }) {
  return (
    <section className="panel" aria-labelledby="trazas">
      <h2 id="trazas">Traza de ejecución</h2>
      {error && <p role="alert">{error}</p>}
      <ol className="registros">
        {eventos.map(evento => (
          <li key={evento.evento_id} value={evento.secuencia}>
            <strong>{evento.tipo_evento} · {evento.estado}</strong>
            <div>{evento.etapa} · {evento.origen} · {evento.fecha_hora}</div>
            {evento.detalles.metodo && (
              <div>
                {evento.detalles.metodo} {evento.detalles.herramienta} · MCP {evento.detalles.versionProtocolo}
                <br />Sesión {evento.detalles.sesionId} · llamada {evento.detalles.solicitudId}
              </div>
            )}
            {evento.detalles.versionMotor && <div>Motor v{evento.detalles.versionMotor}</div>}
            {evento.referencia_interna?.tipo === "REPRODUCCION" && (
              <div>Comparación <code>{evento.referencia_interna.id}</code></div>
            )}
            {evento.codigo_motivo && <div>{evento.codigo_motivo}</div>}
            {evento.referencia_interna?.tipo === "COBERTURA" && (
              <a href={`#cobertura-${evento.referencia_interna.id}`}>Ver cobertura referenciada</a>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}

export function Auditoria({ token }) {
  const [id, setId] = useState("");
  const [consulta, setConsulta] = useState(null);
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(false);
  const [recarga, setRecarga] = useState(0);
  const [intento, setIntento] = useState(null);

  function consultarAuditoria(auditoriaId) {
    if (id !== auditoriaId) {
      setConsulta(null);
      setId(auditoriaId);
    }
    setRecarga(valor => valor + 1);
  }

  async function solicitar(datos) {
    const contenido = JSON.stringify(datos);
    const clave = intento?.contenido === contenido ? intento.clave : crypto.randomUUID();
    setIntento({ contenido, clave });
    setCargando(true);
    setError("");
    try {
      const solicitud = await api(token, "/auditorias", {
        method: "POST", headers: { "Idempotency-Key": clave }, body: contenido,
      });
      setIntento(null);
      consultarAuditoria(solicitud.auditoriaId);
    } catch (problema) {
      setError(problema.message);
    } finally {
      setCargando(false);
    }
  }

  useEffect(() => {
    if (!id) return;
    const control = new AbortController();
    let espera;

    async function leer() {
      try {
        const ruta = `/auditorias/${encodeURIComponent(id)}`;
        const auditoria = await api(token, ruta, { signal: control.signal });
        const evaluaciones = [...auditoria.evaluaciones];
        let cursor = auditoria.siguienteCursor;
        while (cursor !== null) {
          const pagina = await api(token, `${ruta}?cursor=${encodeURIComponent(cursor)}`, { signal: control.signal });
          evaluaciones.push(...pagina.evaluaciones);
          cursor = pagina.siguienteCursor;
        }
        const [trazas, hallazgos] = await Promise.all([
          paginas(token, `${ruta}/trazas`, "eventos", control.signal)
            .then(eventos => ({ eventos, error: "" }))
            .catch(problema => {
              if (problema.status !== 410) throw problema;
              return { eventos: [], error: problema.message };
            }),
          paginas(token, `/hallazgos?auditoriaId=${encodeURIComponent(id)}`, "hallazgos", control.signal),
        ]);
        if (control.signal.aborted) return;
        setConsulta({ auditoria, evaluaciones, trazas, hallazgos });
        setError("");
        const proyectados = new Set(hallazgos.map(hallazgo => hallazgo.evaluacionId));
        const faltaProyeccion = evaluaciones.some(e => e.estado === "POSIBLE_INCONSISTENCIA"
          && !proyectados.has(e.evaluacionId));
        if (activas.has(auditoria.estado) || faltaProyeccion) espera = setTimeout(leer, 1000);
      } catch (problema) {
        if (!control.signal.aborted) setError(problema.message);
      }
    }

    leer();
    return () => {
      control.abort();
      clearTimeout(espera);
    };
  }, [id, recarga, token]);

  return (
    <>
      <section className="panel" aria-labelledby="solicitud">
        <h1 id="solicitud">Auditoría de autorizaciones</h1>
        <Solicitud enviar={solicitar} cargando={cargando} />
        <form className="consulta" onSubmit={evento => {
          evento.preventDefault();
          consultarAuditoria(new FormData(evento.currentTarget).get("auditoriaId").trim());
        }}>
          <label>ID de auditoría existente <input name="auditoriaId" required /></label>
          <button className="secundario">Consultar</button>
        </form>
        {error && <p role="alert">{error}</p>}
      </section>
      {consulta && (
        <>
          <div className="resumen" role="status">
            <strong>{consulta.auditoria.estado}</strong>
            <code>{consulta.auditoria.auditoriaId}</code>
            <span>Motor v{consulta.auditoria.motorVersion}</span>
            <span>{consulta.auditoria.politicaRefs.map(p => `${p.id}@${p.version}`).join(", ")}</span>
          </div>
          <Resultados evaluaciones={consulta.evaluaciones} />
          {["COMPLETADA", "COMPLETADA_PARCIAL"].includes(consulta.auditoria.estado) && (
            <Reproduccion key={consulta.auditoria.auditoriaId} auditoriaId={consulta.auditoria.auditoriaId}
              token={token} actualizar={() => setRecarga(valor => valor + 1)} />
          )}
          <Trazas {...consulta.trazas} />
          <Cobertura cobertura={consulta.auditoria.cobertura} />
          <Hallazgos token={token} hallazgos={consulta.hallazgos} evaluaciones={consulta.evaluaciones}
            actualizar={() => setRecarga(valor => valor + 1)} />
        </>
      )}
    </>
  );
}
