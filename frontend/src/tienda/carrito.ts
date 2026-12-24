/**
 * Carrito en el navegador (localStorage). No aparta unidades: solo el pedido las aparta.
 * Guarda lo necesario para mostrarlo sin conexión; precio y disponibilidad se vuelven a
 * consultar con pedidos/cotizar/ cada vez que se abre.
 */
import { useSyncExternalStore } from 'react'

import { guardarJson, leerJson } from '../utilidades/almacen'

const CLAVE = 'buho.carrito'
/** La API acepta pocas unidades por pedido; esto evita cantidades absurdas en el navegador. */
export const MAXIMO_POR_LINEA = 99

export type LineaCarrito = {
  variacion: number
  cantidad: number
  producto: number
  nombre: string
  /** "Negro · Talla M", o vacío si el producto no tiene opciones. */
  detalle: string
  imagen: string | null
  /** Precio final cuando se agregó, para avisar si cambió. */
  precioVisto: string
}

const oyentes = new Set<() => void>()
let lineas: LineaCarrito[] = leer()

function leer(): LineaCarrito[] {
  const guardado = leerJson<unknown>(CLAVE, [])
  if (!Array.isArray(guardado)) return []
  return guardado.filter(
    (l): l is LineaCarrito =>
      !!l &&
      typeof l === 'object' &&
      Number.isInteger((l as LineaCarrito).variacion) &&
      Number.isInteger((l as LineaCarrito).cantidad) &&
      (l as LineaCarrito).cantidad > 0,
  )
}

function publicar(nuevas: LineaCarrito[]) {
  lineas = nuevas
  guardarJson(CLAVE, nuevas)
  oyentes.forEach((fn) => fn())
}

function suscribir(fn: () => void) {
  oyentes.add(fn)
  // Otra pestaña cambió el carrito
  const alCambiar = (e: StorageEvent) => {
    if (e.key === CLAVE || e.key === null) {
      lineas = leer()
      fn()
    }
  }
  window.addEventListener('storage', alCambiar)
  return () => {
    oyentes.delete(fn)
    window.removeEventListener('storage', alCambiar)
  }
}

export function lineasCarrito(): LineaCarrito[] {
  return lineas
}

export function agregarAlCarrito(linea: LineaCarrito): void {
  const existente = lineas.find((l) => l.variacion === linea.variacion)
  if (existente) {
    publicar(
      lineas.map((l) =>
        l.variacion === linea.variacion
          ? {
              ...linea,
              cantidad: Math.min(MAXIMO_POR_LINEA, l.cantidad + linea.cantidad),
            }
          : l,
      ),
    )
  } else {
    publicar([...lineas, { ...linea, cantidad: Math.min(MAXIMO_POR_LINEA, linea.cantidad) }])
  }
}

export function cambiarCantidad(variacion: number, cantidad: number): void {
  if (cantidad <= 0) return quitarDelCarrito(variacion)
  publicar(
    lineas.map((l) =>
      l.variacion === variacion ? { ...l, cantidad: Math.min(MAXIMO_POR_LINEA, cantidad) } : l,
    ),
  )
}

export function quitarDelCarrito(variacion: number): void {
  publicar(lineas.filter((l) => l.variacion !== variacion))
}

/** Guarda el precio actual como "visto" (después de avisar que cambió). */
export function actualizarPreciosVistos(precios: Map<number, string>): void {
  if (!lineas.some((l) => precios.has(l.variacion) && precios.get(l.variacion) !== l.precioVisto))
    return
  publicar(
    lineas.map((l) =>
      precios.has(l.variacion)
        ? { ...l, precioVisto: precios.get(l.variacion) ?? l.precioVisto }
        : l,
    ),
  )
}

export function vaciarCarrito(): void {
  publicar([])
}

/** Para las pruebas: vuelve a leer localStorage. */
export function recargarCarrito(): void {
  lineas = leer()
  oyentes.forEach((fn) => fn())
}

export function useCarrito() {
  const actuales = useSyncExternalStore(suscribir, lineasCarrito, lineasCarrito)
  const unidades = actuales.reduce((suma, l) => suma + l.cantidad, 0)
  return { lineas: actuales, unidades }
}

/** Lo que se envía a la API: solo variación y cantidad. */
export function productosParaApi(lista: LineaCarrito[]) {
  return lista.map((l) => ({ variacion: l.variacion, cantidad: l.cantidad }))
}
