import { useId, type Ref, type TextareaHTMLAttributes } from 'react'

import estilos from './Campo.module.css'

type Props = TextareaHTMLAttributes<HTMLTextAreaElement> & {
  etiqueta: string
  error?: string
  ayuda?: string
  ref?: Ref<HTMLTextAreaElement>
}

/** Texto largo con su label, ayuda y error accesibles (como Campo). */
export function AreaTexto({ etiqueta, error, ayuda, id, className, ref, ...resto }: Props) {
  const generado = useId()
  const idCampo = id ?? generado
  const idAyuda = ayuda ? `${idCampo}-ayuda` : undefined
  const idError = error ? `${idCampo}-error` : undefined
  return (
    <div className={[estilos.campo, className].filter(Boolean).join(' ')}>
      <label htmlFor={idCampo} className={estilos.etiqueta}>
        {etiqueta}
      </label>
      <textarea
        id={idCampo}
        ref={ref}
        rows={4}
        className={`${estilos.control} ${estilos.area}`}
        aria-invalid={error ? true : undefined}
        aria-describedby={[idAyuda, idError].filter(Boolean).join(' ') || undefined}
        {...resto}
      />
      {ayuda && (
        <p id={idAyuda} className={estilos.ayuda}>
          {ayuda}
        </p>
      )}
      {error && (
        <p id={idError} className={estilos.error}>
          {error}
        </p>
      )}
    </div>
  )
}
