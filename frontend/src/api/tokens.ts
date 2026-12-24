/**
 * Tokens de la sesión (JWT).
 * - El de acceso vive solo en memoria: se pierde al recargar y se renueva con el de renovación.
 * - El de renovación va en localStorage por ahora (antes de publicar se evaluará una cookie httpOnly).
 */
const CLAVE_RENOVACION = 'buho.renovacion'

let acceso: string | null = null
const alExpirar = new Set<() => void>()

export function tokenAcceso(): string | null {
  return acceso
}

export function tokenRenovacion(): string | null {
  try {
    return localStorage.getItem(CLAVE_RENOVACION)
  } catch {
    return null
  }
}

export function guardarTokens(nuevoAcceso: string, nuevaRenovacion?: string): void {
  acceso = nuevoAcceso
  if (nuevaRenovacion) localStorage.setItem(CLAVE_RENOVACION, nuevaRenovacion)
}

export function borrarTokens(): void {
  acceso = null
  try {
    localStorage.removeItem(CLAVE_RENOVACION)
  } catch {
    /* sin almacenamiento: no hay nada que borrar */
  }
}

/** Avisa cuando la sesión venció y no se pudo renovar (para pedir el ingreso sin perder el carrito). */
export function escucharSesionVencida(fn: () => void): () => void {
  alExpirar.add(fn)
  return () => alExpirar.delete(fn)
}

export function avisarSesionVencida(): void {
  alExpirar.forEach((fn) => fn())
}
