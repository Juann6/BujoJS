import { CheckCircle2, Info } from 'lucide-react'
import type { ReactNode } from 'react'

import estilos from './Aviso.module.css'

type Props = { tono?: 'info' | 'ok'; children: ReactNode }

/** Mensaje informativo o de éxito (los errores van en AvisoError). */
export function Aviso({ tono = 'info', children }: Props) {
  const Icono = tono === 'ok' ? CheckCircle2 : Info
  return (
    <div className={`${estilos.aviso} ${estilos[tono]}`} role="status">
      <Icono size={18} aria-hidden="true" className={estilos.icono} />
      <div className={estilos.texto}>{children}</div>
    </div>
  )
}
