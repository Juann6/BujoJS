const formato = new Intl.NumberFormat('es-CO', {
  style: 'currency',
  currency: 'COP',
  minimumFractionDigits: 0,
  maximumFractionDigits: 0,
})

/**
 * Muestra un monto de la API ("45900.00") en pesos: "$ 45.900".
 * Solo formatea: los montos los calcula la API (la caja solo cuenta el cambio, en utilidades/dinero).
 * Ojo: Intl separa el signo con un espacio que no se parte (U+00A0).
 */
export function formatearPesos(valor: string | number | null | undefined): string {
  if (valor === null || valor === undefined || valor === '') return '—'
  const numero = typeof valor === 'number' ? valor : Number(valor)
  if (!Number.isFinite(numero)) return '—'
  return formato.format(numero)
}
