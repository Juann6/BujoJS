/**
 * Cuentas de dinero en centavos enteros (nunca con decimales de JavaScript).
 * Solo las usa la caja: para el cambio del efectivo y para no cobrar más de lo que falta.
 * Los totales de la venta los sigue calculando la API.
 */

/** "45900.00" (API) o 45900 → 4590000 centavos. Lo que no es número cuenta como 0. */
export function aCentavos(valor: string | number | null | undefined): number {
  const numero = typeof valor === 'number' ? valor : Number(valor)
  return Number.isFinite(numero) ? Math.round(numero * 100) : 0
}

/** 4590000 → "45900.00", el formato que espera la API. */
export function deCentavos(centavos: number): string {
  return (centavos / 100).toFixed(2)
}

/**
 * Lee lo que escribe el vendedor: "45900", "45.900", "$ 45.900" o "45.900,50".
 * El punto separa miles y la coma, decimales (como en Colombia). Devuelve centavos,
 * o null si está vacío o no es un monto válido.
 */
export function leerPesos(texto: string): number | null {
  const limpio = texto.replace(/[\s$]/g, '').replace(/\./g, '').replace(',', '.')
  if (!limpio || !/^\d+(\.\d{1,2})?$/.test(limpio)) return null
  return aCentavos(limpio)
}
