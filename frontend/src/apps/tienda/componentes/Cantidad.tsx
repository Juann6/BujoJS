import { Minus, Plus } from 'lucide-react'

import estilos from './Tienda.module.css'

type Props = {
  valor: number
  alCambiar: (valor: number) => void
  maximo: number
  /** Nombre accesible: "Cantidad de Buzo Flor". */
  etiqueta: string
  desactivado?: boolean
}

/** Selector de cantidad con botones grandes (área táctil de 44 px). */
export function Cantidad({ valor, alCambiar, maximo, etiqueta, desactivado = false }: Props) {
  return (
    <div className={estilos.cantidad} role="group" aria-label={etiqueta}>
      <button
        type="button"
        aria-label="Quitar uno"
        disabled={desactivado || valor <= 1}
        onClick={() => alCambiar(valor - 1)}
      >
        <Minus size={18} aria-hidden="true" />
      </button>
      <output aria-live="polite" aria-label="Cantidad">
        {valor}
      </output>
      <button
        type="button"
        aria-label="Agregar uno"
        disabled={desactivado || valor >= maximo}
        onClick={() => alCambiar(valor + 1)}
      >
        <Plus size={18} aria-hidden="true" />
      </button>
    </div>
  )
}
