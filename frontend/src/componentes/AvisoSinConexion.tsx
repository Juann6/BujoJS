import { WifiOff } from 'lucide-react'
import { useSyncExternalStore } from 'react'

function suscribir(avisar: () => void) {
  window.addEventListener('online', avisar)
  window.addEventListener('offline', avisar)
  return () => {
    window.removeEventListener('online', avisar)
    window.removeEventListener('offline', avisar)
  }
}

/**
 * Franja fija mientras el navegador no tiene conexión. Las consultas se repiten solas al volver
 * la conexión (TanStack Query), así que no hace falta recargar.
 */
export function AvisoSinConexion() {
  const enLinea = useSyncExternalStore(
    suscribir,
    () => navigator.onLine,
    () => true,
  )
  if (enLinea) return null
  return (
    <div className="aviso-sin-conexion" role="status">
      <WifiOff size={18} aria-hidden="true" />
      Sin conexión a internet. Lo que hagas no se guardará hasta que vuelva la conexión.
    </div>
  )
}
