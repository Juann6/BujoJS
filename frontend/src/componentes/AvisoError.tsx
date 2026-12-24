import { AlertCircle } from 'lucide-react'

import { ErrorApi, mensajeDeError } from '../api/errores'
import estilos from './AvisoError.module.css'
import { Boton } from './Boton'

type Props = {
  /** Un ErrorApi, cualquier error o un texto. Si es null no se muestra nada. */
  error: unknown
  reintentar?: () => void
}

/** Muestra el `detail` de la API arriba del formulario o de la pantalla. Nunca deja la pantalla en blanco. */
export function AvisoError({ error, reintentar }: Props) {
  if (!error) return null
  const mensaje = typeof error === 'string' ? error : mensajeDeError(error)
  const espera = error instanceof ErrorApi ? error.esperaSegundos : null
  return (
    <div className={estilos.aviso} role="alert">
      <AlertCircle size={18} aria-hidden="true" className={estilos.icono} />
      <div className={estilos.texto}>
        <p>{mensaje}</p>
        {espera !== null && <p>Espera {espera} segundos antes de intentarlo de nuevo.</p>}
      </div>
      {reintentar && (
        <Boton variante="secundario" onClick={reintentar}>
          Reintentar
        </Boton>
      )}
    </div>
  )
}
