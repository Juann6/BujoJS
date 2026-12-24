import type { Venta } from './api'

/** Pedido ya pagado (o más adelante): el carrito que lo originó se puede vaciar. */
export function estaPagado(pedido: Pick<Venta, 'estado'>): boolean {
  return ['PAGADA', 'ENVIADA', 'ENTREGADA'].includes(pedido.estado)
}

/** El pago pendiente con la pasarela, si lo hay. */
export function pagoPendiente(pedido: Pick<Venta, 'pagos'>) {
  return pedido.pagos.find((p) => p.metodo === 'PASARELA' && p.estado === 'PENDIENTE') ?? null
}

export function unidades(pedido: Pick<Venta, 'detalles'>): number {
  return pedido.detalles.reduce((suma, d) => suma + d.cantidad, 0)
}

const horaCorta = new Intl.DateTimeFormat('es-CO', { hour: 'numeric', minute: '2-digit' })

export function formatearHora(iso: string | null | undefined): string {
  if (!iso) return ''
  const fecha = new Date(iso)
  return Number.isNaN(fecha.getTime()) ? '' : horaCorta.format(fecha)
}
