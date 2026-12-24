import type { FiltrosCatalogo } from './api'

export const POR_PAGINA = 12

/** Orden en la URL (palabras) → orden de la API. */
export const ORDENES: Record<string, { texto: string; api?: string }> = {
  '': { texto: 'Recomendados' },
  menor: { texto: 'Menor precio', api: 'precio' },
  mayor: { texto: 'Mayor precio', api: '-precio' },
  nuevos: { texto: 'Más nuevos', api: '-fecha_creacion' },
}

function entero(valor: string | null): number | undefined {
  if (!valor) return undefined
  const n = Number(valor)
  return Number.isFinite(n) && n >= 0 ? Math.floor(n) : undefined
}

/** Filtros de la URL (?q=&categoria=&talla=&color=&min=&max=&disponibles=1&orden=) → API. */
export function filtrosDesdeUrl(p: URLSearchParams): FiltrosCatalogo {
  const filtros: FiltrosCatalogo = {}
  const q = p.get('q')?.trim()
  if (q) filtros.search = q
  const categoria = p.get('categoria')
  if (categoria) filtros.categoria_slug = categoria
  const talla = entero(p.get('talla'))
  if (talla) filtros.talla = talla
  const color = entero(p.get('color'))
  if (color) filtros.color = color
  const min = entero(p.get('min'))
  if (min !== undefined) filtros.precio_min = min
  const max = entero(p.get('max'))
  if (max !== undefined) filtros.precio_max = max
  if (p.get('disponibles') === '1') filtros.disponible = true
  const orden = ORDENES[p.get('orden') ?? '']?.api
  if (orden) filtros.ordering = orden
  return filtros
}
