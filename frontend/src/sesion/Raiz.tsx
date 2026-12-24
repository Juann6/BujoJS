import { GuardaClaveTemporal } from './Guardas'
import { ProveedorSesion } from './ProveedorSesion'

/** Ruta raíz: la sesión envuelve las tres aplicaciones. */
export function Raiz() {
  return (
    <ProveedorSesion>
      <GuardaClaveTemporal />
    </ProveedorSesion>
  )
}
