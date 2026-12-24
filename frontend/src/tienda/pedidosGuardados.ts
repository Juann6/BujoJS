/**
 * Pedidos hechos desde este navegador: el código y el correo con que se hicieron.
 * Sirven para volver a ver el pedido sin cuenta (pedidos/consultar/), por ejemplo al regresar
 * de la pasarela, y para prellenar los datos de la próxima compra.
 */
import { borrarClave, guardarJson, leerJson } from '../utilidades/almacen'

const CLAVE_PEDIDOS = 'buho.pedidos'
const CLAVE_ACTUAL = 'buho.pedido-actual'
const CLAVE_DATOS = 'buho.datos-compra'
const MAXIMO = 20

type Guardado = { codigo: string; correo: string }

export function guardarPedido(codigo: string, correo: string): void {
  const otros = leerJson<Guardado[]>(CLAVE_PEDIDOS, []).filter(
    (p) => p.codigo.toUpperCase() !== codigo.toUpperCase(),
  )
  guardarJson(CLAVE_PEDIDOS, [{ codigo, correo }, ...otros].slice(0, MAXIMO))
}

export function correoDelPedido(codigo: string): string | null {
  const pedido = leerJson<Guardado[]>(CLAVE_PEDIDOS, []).find(
    (p) => p.codigo.toUpperCase() === codigo.toUpperCase(),
  )
  return pedido?.correo ?? null
}

/** El pedido que se está pagando con el carrito actual (el carrito se vacía cuando se paga). */
export function marcarPedidoActual(codigo: string): void {
  guardarJson(CLAVE_ACTUAL, codigo)
}

export function pedidoActual(): string | null {
  return leerJson<string | null>(CLAVE_ACTUAL, null)
}

export function olvidarPedidoActual(): void {
  borrarClave(CLAVE_ACTUAL)
}

export type DatosComprador = {
  nombre: string
  correo: string
  celular: string
  tipoEnvio: 'LOCAL' | 'ENVIO'
  direccion: string
  ciudad: string
}

export function datosGuardados(): Partial<DatosComprador> {
  return leerJson<Partial<DatosComprador>>(CLAVE_DATOS, {})
}

export function guardarDatos(datos: DatosComprador): void {
  guardarJson(CLAVE_DATOS, datos)
}
