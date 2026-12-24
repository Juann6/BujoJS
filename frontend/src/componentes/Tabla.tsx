import type { ReactNode } from 'react'

import estilos from './Tabla.module.css'

export type Columna<T> = {
  clave: string
  titulo: string
  /** 'num' alinea a la derecha con cifras tabulares (montos, cantidades). */
  alinear?: 'num'
  celda: (fila: T) => ReactNode
}

type Props<T> = {
  /** Título accesible de la tabla (se lee, no se ve). */
  titulo: string
  columnas: Columna<T>[]
  filas: T[]
  claveFila: (fila: T) => string | number
  vacio?: string
}

export function Tabla<T>({
  titulo,
  columnas,
  filas,
  claveFila,
  vacio = 'No hay datos para mostrar.',
}: Props<T>) {
  return (
    <div className={estilos.contenedor}>
      <table className={estilos.tabla}>
        <caption className="solo-lectores">{titulo}</caption>
        <thead>
          <tr>
            {columnas.map((c) => (
              <th key={c.clave} scope="col" className={c.alinear === 'num' ? 'num' : undefined}>
                {c.titulo}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {filas.length === 0 ? (
            <tr>
              <td colSpan={columnas.length} className={estilos.vacio}>
                {vacio}
              </td>
            </tr>
          ) : (
            filas.map((fila) => (
              <tr key={claveFila(fila)}>
                {columnas.map((c) => (
                  <td key={c.clave} className={c.alinear === 'num' ? 'num' : undefined}>
                    {c.celda(fila)}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  )
}
