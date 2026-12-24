/** Dirección de la API, sin barra al final. Sale de VITE_API_URL (ver .env.example). */
export const API_URL: string = (
  import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000/api/v1'
).replace(/\/+$/, '')

/**
 * Base para el cliente tipado: las rutas del esquema ya incluyen /api/v1/
 * (por ejemplo '/api/v1/productos/'), así que aquí va solo el servidor.
 */
export const API_SERVIDOR: string = API_URL.replace(/\/api\/v1$/, '')
