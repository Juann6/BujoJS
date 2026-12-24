import type { ButtonHTMLAttributes, ReactNode } from 'react'

import estilos from './Boton.module.css'

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  variante?: 'principal' | 'secundario' | 'peligro'
  tamano?: 'normal' | 'grande'
  /** Mientras espera respuesta: se desactiva para evitar dobles envíos. */
  cargando?: boolean
  icono?: ReactNode
  anchoCompleto?: boolean
}

export function Boton({
  variante = 'principal',
  tamano = 'normal',
  cargando = false,
  icono,
  anchoCompleto = false,
  disabled,
  type = 'button',
  className,
  children,
  ...resto
}: Props) {
  const clases = [
    estilos.boton,
    estilos[variante],
    tamano === 'grande' && estilos.grande,
    anchoCompleto && estilos.anchoCompleto,
    className,
  ]
    .filter(Boolean)
    .join(' ')
  return (
    <button
      type={type}
      className={clases}
      disabled={disabled || cargando}
      aria-busy={cargando || undefined}
      {...resto}
    >
      {cargando ? <span className={estilos.girando} aria-hidden="true" /> : icono}
      <span>{children}</span>
    </button>
  )
}
