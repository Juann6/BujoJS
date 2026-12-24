import { useId, type InputHTMLAttributes } from 'react'

import estilos from './Campo.module.css'

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> & {
  etiqueta: string
  ayuda?: string
}

/** Casilla de verificación con su texto y una ayuda opcional debajo. */
export function Casilla({ etiqueta, ayuda, id, ...resto }: Props) {
  const generado = useId()
  const idCampo = id ?? generado
  return (
    <div className={estilos.casilla}>
      <input
        id={idCampo}
        type="checkbox"
        aria-describedby={ayuda ? `${idCampo}-ayuda` : undefined}
        {...resto}
      />
      <div>
        <label htmlFor={idCampo}>{etiqueta}</label>
        {ayuda && (
          <p id={`${idCampo}-ayuda`} className={estilos.ayuda}>
            {ayuda}
          </p>
        )}
      </div>
    </div>
  )
}
