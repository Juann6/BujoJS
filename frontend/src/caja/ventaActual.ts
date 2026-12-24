/**
 * La venta que el vendedor está armando, guardada en el navegador para no perderla
 * si recarga la página. Se guarda por usuario: dos vendedores en el mismo equipo no se mezclan.
 */
import { borrarClave, leerJson, guardarJson } from '../utilidades/almacen'

const clave = (usuario: string) => `buho.caja.venta.${usuario}`

export function leerVentaActual(usuario: string): number | null {
  const id = leerJson<unknown>(clave(usuario), null)
  return typeof id === 'number' && Number.isInteger(id) && id > 0 ? id : null
}

export function guardarVentaActual(usuario: string, id: number): void {
  guardarJson(clave(usuario), id)
}

export function olvidarVentaActual(usuario: string): void {
  borrarClave(clave(usuario))
}
