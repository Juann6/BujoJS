import { useId, type Ref, type SelectHTMLAttributes } from 'react'

import estilos from './Campo.module.css'

export type Opcion = { valor: string; texto: string; desactivada?: boolean }

type Props = SelectHTMLAttributes<HTMLSelectElement> & {
  etiqueta: string
  opciones: Opcion[]
  /** Texto de la primera opción vacía (por ejemplo "Elige una categoría"). */
  vacia?: string
  error?: string
  ayuda?: string
  ref?: Ref<HTMLSelectElement>
}

export function Selector({
  etiqueta,
  opciones,
  vacia,
  error,
  ayuda,
  id,
  className,
  ref,
  ...resto
}: Props) {
  const generado = useId()
  const idCampo = id ?? generado
  const idAyuda = ayuda ? `${idCampo}-ayuda` : undefined
  const idError = error ? `${idCampo}-error` : undefined
  return (
    <div className={[estilos.campo, className].filter(Boolean).join(' ')}>
      <label htmlFor={idCampo} className={estilos.etiqueta}>
        {etiqueta}
      </label>
      <select
        id={idCampo}
        ref={ref}
        className={estilos.control}
        aria-invalid={error ? true : undefined}
        aria-describedby={[idAyuda, idError].filter(Boolean).join(' ') || undefined}
        {...resto}
      >
        {vacia !== undefined && <option value="">{vacia}</option>}
        {opciones.map((o) => (
          <option key={o.valor} value={o.valor} disabled={o.desactivada}>
            {o.texto}
          </option>
        ))}
      </select>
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
