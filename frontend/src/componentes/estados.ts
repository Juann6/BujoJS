/**
 * Etiqueta y color de cada estado de la API (tabla de docs/front/funcionalidades.md).
 * Verde: terminado bien; amarillo: espera una acción; rojo: problema; azul: en curso; gris: cerrado.
 */
export type Tono = 'ok' | 'espera' | 'error' | 'info' | 'cerrado'
export type TipoEstado = 'venta' | 'pago' | 'compra' | 'turno'

type Definicion = { texto: string; tono: Tono }

export const ESTADOS: Record<TipoEstado, Record<string, Definicion>> = {
  venta: {
    ABIERTA: { texto: 'Abierta', tono: 'espera' },
    PENDIENTE_PAGO: { texto: 'Esperando pago', tono: 'espera' },
    PAGADA: { texto: 'Pagada', tono: 'ok' },
    ENVIADA: { texto: 'Enviada', tono: 'info' },
    ENTREGADA: { texto: 'Entregada', tono: 'ok' },
    VENCIDA: { texto: 'Reserva vencida', tono: 'cerrado' },
    REQUIERE_REEMBOLSO: { texto: 'Requiere reembolso', tono: 'error' },
    CANCELADA: { texto: 'Cancelada', tono: 'cerrado' },
  },
  pago: {
    PENDIENTE: { texto: 'Pendiente', tono: 'espera' },
    CONFIRMADO: { texto: 'Confirmado', tono: 'ok' },
    RECHAZADO: { texto: 'Rechazado', tono: 'error' },
    REEMBOLSADO: { texto: 'Reembolsado', tono: 'cerrado' },
  },
  compra: {
    BORRADOR: { texto: 'Borrador', tono: 'espera' },
    RECIBIDA: { texto: 'Recibida', tono: 'ok' },
    ANULADA: { texto: 'Anulada', tono: 'cerrado' },
  },
  turno: {
    ABIERTO: { texto: 'Abierto', tono: 'info' },
    CERRADO: { texto: 'Cerrado', tono: 'cerrado' },
  },
}

export function definicionEstado(
  tipo: TipoEstado,
  estado: string,
  conDiferencia = false,
): Definicion {
  if (tipo === 'turno' && estado === 'CERRADO' && conDiferencia) {
    return { texto: 'Cerrado con diferencia', tono: 'error' }
  }
  return ESTADOS[tipo][estado] ?? { texto: estado, tono: 'cerrado' }
}
