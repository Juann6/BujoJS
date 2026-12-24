import { formatearPesos } from '../../../utilidades/pesos'
import estilos from './Tienda.module.css'

type Props = {
  final: string | null | undefined
  /** Precio antes del descuento; solo se muestra tachado si es distinto. */
  antes?: string | null
  desde?: boolean
  grande?: boolean
}

/** Precio tal como lo envía la API (nunca se calcula en el front). */
export function Precio({ final, antes, desde = false, grande = false }: Props) {
  const conDescuento = Boolean(antes && final && antes !== final)
  return (
    <span className={`${estilos.precio} ${grande ? estilos.precioGrande : ''}`}>
      {desde && <span className={estilos.desde}>Desde </span>}
      <span className={conDescuento ? estilos.precioDescuento : undefined}>
        {formatearPesos(final)}
      </span>
      {conDescuento && (
        <>
          {' '}
          <span className="solo-lectores">antes</span>
          <s className={estilos.precioAntes}>{formatearPesos(antes)}</s>
        </>
      )}
    </span>
  )
}
