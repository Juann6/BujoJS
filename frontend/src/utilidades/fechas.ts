const fechaCorta = new Intl.DateTimeFormat('es-CO', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
})
const fechaHora = new Intl.DateTimeFormat('es-CO', {
  day: 'numeric',
  month: 'short',
  hour: 'numeric',
  minute: '2-digit',
})

/** "24 dic 2026" a partir de una fecha ISO de la API. */
export function formatearFecha(iso: string | null | undefined): string {
  if (!iso) return '—'
  const fecha = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso)
  return Number.isNaN(fecha.getTime()) ? '—' : fechaCorta.format(fecha)
}

/** "24 dic, 3:45 p. m." */
export function formatearFechaHora(iso: string | null | undefined): string {
  if (!iso) return '—'
  const fecha = new Date(iso)
  return Number.isNaN(fecha.getTime()) ? '—' : fechaHora.format(fecha)
}
