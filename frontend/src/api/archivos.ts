/**
 * Peticiones que el cliente tipado no cubre bien: PDFs (etiquetas) y subida de fotos (multipart).
 * Usan la misma sesión que el cliente (token y renovación).
 */
import { guardarArchivo } from '../utilidades/navegador'
import { fetchConSesion } from './cliente'
import { API_URL } from './config'
import { errorDesdeRespuesta, errorSinConexion } from './errores'

async function enviar(ruta: string, init: RequestInit): Promise<Response> {
  let respuesta: Response
  try {
    respuesta = await fetchConSesion(new Request(`${API_URL}${ruta}`, init))
  } catch {
    throw errorSinConexion()
  }
  if (!respuesta.ok) {
    const cuerpo: unknown = await respuesta.json().catch(() => null)
    throw errorDesdeRespuesta(respuesta.status, cuerpo)
  }
  return respuesta
}

/** Pide un PDF y lo descarga con el nombre dado. `cuerpo` va como JSON (POST); sin cuerpo es GET. */
export async function descargarPdf(ruta: string, nombre: string, cuerpo?: unknown): Promise<void> {
  const init: RequestInit =
    cuerpo === undefined
      ? { method: 'GET' }
      : {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(cuerpo),
        }
  const respuesta = await enviar(ruta, init)
  guardarArchivo(await respuesta.blob(), nombre)
}

/** Envía un formulario con archivos (multipart) y devuelve la respuesta JSON. */
export async function enviarFormulario<T>(ruta: string, formulario: FormData): Promise<T> {
  const respuesta = await enviar(ruta, { method: 'POST', body: formulario })
  return (await respuesta.json()) as T
}
