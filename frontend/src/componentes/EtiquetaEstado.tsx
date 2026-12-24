import { definicionEstado, type TipoEstado } from './estados'
import estilos from './EtiquetaEstado.module.css'

type Props = {
  tipo: TipoEstado
  estado: string
  /** Solo turnos: un turno cerrado con diferencia de efectivo se ve en rojo. */
  conDiferencia?: boolean
}

export function EtiquetaEstado({ tipo, estado, conDiferencia = false }: Props) {
  const { texto, tono } = definicionEstado(tipo, estado, conDiferencia)
  return (
    <span className={`${estilos.etiqueta} ${estilos[tono]}`} data-tono={tono}>
      {texto}
    </span>
  )
}
