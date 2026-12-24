import { useId, type InputHTMLAttributes, type Ref } from 'react'

import estilos from './Campo.module.css'

type Props = InputHTMLAttributes<HTMLInputElement> & {
  etiqueta: string
  error?: string
  ayuda?: string
  ref?: Ref<HTMLInputElement>
}

/** Campo de texto con su label, ayuda y error accesibles. Funciona con React Hook Form (register). */
export function Campo({ etiqueta, error, ayuda, id, className, ref, ...resto }: Props) {
  const generado = useId()
  const idCampo = id ?? generado
  const idAyuda = ayuda ? `${idCampo}-ayuda` : undefined
  const idError = error ? `${idCampo}-error` : undefined
  return (
    <div className={[estilos.campo, className].filter(Boolean).join(' ')}>
      <label htmlFor={idCampo} className={estilos.etiqueta}>
        {etiqueta}
      </label>
      <input
        id={idCampo}
        ref={ref}
        className={estilos.control}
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
