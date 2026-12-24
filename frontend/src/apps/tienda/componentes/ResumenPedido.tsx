import type { Venta } from '../../../tienda/api'
import { unidades } from '../../../tienda/pedido'
import { formatearPesos } from '../../../utilidades/pesos'
import estilos from '../Compra.module.css'
import t from './Tienda.module.css'

/** Productos, envío y total de un pedido, tal como los calculó la API. */
export function ResumenPedido({
  pedido,
  conDetalles = false,
}: {
  pedido: Venta
  conDetalles?: boolean
}) {
  const n = unidades(pedido)
  let envio: string
  if (pedido.tipo_envio === 'LOCAL') envio = 'Gratis'
  else if (pedido.envio_por_confirmar) envio = 'Por confirmar'
  else envio = Number(pedido.costo_envio) === 0 ? 'Gratis' : formatearPesos(pedido.costo_envio)
  const pagado = Number(pedido.total_pagado) > 0 && Number(pedido.saldo_pendiente) <= 0

  return (
    <>
      {conDetalles && (
        <ul className={estilos.detalles} aria-label="Productos del pedido">
          {pedido.detalles.map((d) => (
            <li key={d.id}>
              <span>
                {d.producto}
                {d.talla && d.talla !== 'Única' ? ` · ${d.talla}` : ''}
                {d.cantidad > 1 ? ` × ${d.cantidad}` : ''}
              </span>
              <span>{formatearPesos(d.subtotal)}</span>
            </li>
          ))}
        </ul>
      )}
      <dl className={t.resumen}>
        <div>
          <dt>Productos ({n})</dt>
          <dd>{formatearPesos(pedido.subtotal)}</dd>
        </div>
        <div>
          <dt>
            {pedido.tipo_envio === 'ENVIO'
              ? `Envío${pedido.ciudad_envio ? ` a ${pedido.ciudad_envio}` : ''}`
              : 'Recoger en la tienda'}
          </dt>
          <dd>{envio}</dd>
        </div>
        <div className={t.total}>
          <dt>
            {pagado
              ? 'Total pagado'
              : pedido.envio_por_confirmar
                ? 'Total sin envío'
                : 'Total a pagar'}
          </dt>
          <dd>{formatearPesos(pedido.total_venta)}</dd>
        </div>
      </dl>
    </>
  )
}
