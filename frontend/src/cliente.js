export async function api(token, ruta, opciones = {}) {
  const respuesta = await fetch(`/api${ruta}`, {
    ...opciones,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(opciones.body ? { "Content-Type": "application/json" } : {}),
      ...opciones.headers,
    },
  });
  const datos = await respuesta.json();
  if (!respuesta.ok) {
    const error = new Error(datos.mensaje || "La API no pudo completar la operación.");
    error.status = respuesta.status;
    throw error;
  }
  return datos;
}

export async function paginas(token, ruta, campo, signal) {
  const filas = [];
  let cursor = null;
  do {
    const separador = ruta.includes("?") ? "&" : "?";
    const url = cursor === null ? ruta : `${ruta}${separador}cursor=${encodeURIComponent(cursor)}`;
    const datos = await api(token, url, { signal });
    filas.push(...datos[campo]);
    cursor = datos.siguienteCursor;
  } while (cursor !== null);
  return filas;
}
