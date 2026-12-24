import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { CLAVE_ADMIN, claveCompra, type Compra } from '../../admin/api'
import { api, datos } from '../../api/cliente'
import { Casilla } from '../../componentes/Casilla'
import { DialogoConfirmacion } from '../../componentes/DialogoConfirmacion'
import { Selector } from '../../componentes/Selector'

type MedioPago = 'EFECTIVO' | 'TRANSFERENCIA' | 'TARJETA' | 'NEQUI' | 'DAVIPLATA' | 'OTRO'
const MEDIOS: { valor: MedioPago; texto: string }[] = [
  { valor: 'TRANSFERENCIA', texto: 'Transferencia' },
  { valor: 'EFECTIVO', texto: 'Efectivo' },
  { valor: 'TARJETA', texto: 'Tarjeta' },
  { valor: 'NEQUI', texto: 'Nequi' },
  { valor: 'DAVIPLATA', texto: 'Daviplata' },
  { valor: 'OTRO', texto: 'Otro' },
]

type Props = {
  abierto: boolean
  compraId: number
  unidades: number
  alCerrar: () => void
  /** Corre después de recibirla (por ejemplo, para descargar las etiquetas). */
  alRecibir: (compra: Compra) => void | Promise<void>
}

/** Recibir una compra suma su stock y recalcula el costo promedio. Una compra recibida ya no se edita. */
export function DialogoRecibir({ abierto, compraId, unidades, alCerrar, alRecibir }: Props) {
  const consultas = useQueryClient()
  const [pagada, setPagada] = useState(true)
  const [medio, setMedio] = useState<MedioPago>('TRANSFERENCIA')
  return (
    <DialogoConfirmacion
      abierto={abierto}
      titulo={`¿Recibir ${unidades} ${unidades === 1 ? 'unidad' : 'unidades'}?`}
      textoConfirmar="Recibir compra"
      alCancelar={alCerrar}
      alConfirmar={async () => {
        const compra = await datos(
          api.POST('/api/v1/compras/{id}/recibir/', {
            params: { path: { id: compraId } },
            body: { pagada, medio_pago: pagada ? medio : '' },
          }),
        )
        consultas.setQueryData(claveCompra(compraId), compra)
        void consultas.invalidateQueries({ queryKey: CLAVE_ADMIN })
        await alRecibir(compra)
      }}
    >
      <p>
        Las unidades suben al inventario y se recalcula el costo promedio. Después ya no se edita.
      </p>
      <Casilla
        etiqueta="Ya está pagada"
        checked={pagada}
        onChange={(e) => setPagada(e.target.checked)}
        ayuda={pagada ? undefined : 'Queda como cuenta por pagar.'}
      />
      {pagada && (
        <Selector
          etiqueta="Medio de pago"
          value={medio}
          onChange={(e) => setMedio(e.target.value as MedioPago)}
          opciones={MEDIOS}
        />
      )}
    </DialogoConfirmacion>
  )
}
