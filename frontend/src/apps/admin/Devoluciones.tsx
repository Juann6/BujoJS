import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import type { Devolucion } from '../../admin/finanzas'
import { api, datos } from '../../api/cliente'
import { AvisoError } from '../../componentes/AvisoError'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { Selector } from '../../componentes/Selector'
import { Tabla, type Columna } from '../../componentes/Tabla'
import estilos from '../../estilos/pantallas.module.css'
import { NOMBRE_METODO } from '../../caja/api'
import { formatearFechaHora } from '../../utilidades/fechas'
import { formatearPesos } from '../../utilidades/pesos'
import { Paginas } from './Ventas'

const POR_PAGINA = 50

function reembolso(d: Devolucion): string {
  if (d.tipo === 'CAMBIO') return d.venta_nueva ? `Cambio · venta N.º ${d.venta_nueva}` : 'Cambio'
  if (d.forma_reembolso === 'SALDO_A_FAVOR') return 'Saldo a favor'
  return `Reembolso · ${NOMBRE_METODO[d.metodo_reembolso ?? ''] ?? d.metodo_reembolso ?? '—'}`
}

/** A12. Historial de devoluciones y cambios. Se hacen desde la caja. */
export function Devoluciones() {
  const [tipo, setTipo] = useState('')
  const [desde, setDesde] = useState('')
  const [hasta, setHasta] = useState('')
  const [pagina, setPagina] = useState(1)
  const query = {
    pagina,
    tamano: POR_PAGINA,
    estado: 'CONFIRMADA',
    ...(tipo ? { tipo } : {}),
    ...(desde ? { desde } : {}),
    ...(hasta ? { hasta } : {}),
  }
  const devoluciones = useQuery({
    queryKey: ['admin', 'devoluciones', query],
    queryFn: () => datos(api.GET('/api/v1/devoluciones/', { params: { query: query as never } })),
  })
  const cambiar = (set: (v: string) => void) => (v: string) => {
    set(v)
    setPagina(1)
  }
  const columnas: Columna<Devolucion>[] = [
    { clave: 'id', titulo: 'N.º', celda: (d) => d.id },
    {
      clave: 'fecha',
      titulo: 'Fecha',
      celda: (d) => formatearFechaHora(d.fecha_confirmacion ?? d.fecha_creacion),
    },
    { clave: 'venta', titulo: 'Venta', celda: (d) => `N.º ${d.venta}` },
    {
      clave: 'tipo',
      titulo: 'Tipo',
      celda: (d) => (d.tipo === 'CAMBIO' ? 'Cambio' : 'Devolución'),
    },
    {
      clave: 'prendas',
      titulo: 'Prendas',
      celda: (d) => (
        <>
          {d.lineas.map((l) => (
            <div key={l.id}>
              {l.cantidad} × {l.producto}
              {!l.reingresa_stock && ' (no vuelve al stock)'}
            </div>
          ))}
        </>
      ),
    },
    { clave: 'motivo', titulo: 'Motivo', celda: (d) => d.motivo || '—' },
    { clave: 'forma', titulo: 'Se entregó', celda: reembolso },
    {
      clave: 'valor',
      titulo: 'Valor',
      alinear: 'num',
      celda: (d) => formatearPesos(d.valor_total),
    },
  ]
  return (
    <div className={estilos.pagina}>
      <h1 className={estilos.titulo}>Devoluciones y cambios</h1>
      <div className={estilos.filtros}>
        <Selector
          etiqueta="Tipo"
          vacia="Todos"
          value={tipo}
          onChange={(e) => cambiar(setTipo)(e.target.value)}
          opciones={[
            { valor: 'DEVOLUCION', texto: 'Devolución' },
            { valor: 'CAMBIO', texto: 'Cambio' },
          ]}
        />
        <Campo
          etiqueta="Desde"
          type="date"
          value={desde}
          onChange={(e) => cambiar(setDesde)(e.target.value)}
        />
        <Campo
          etiqueta="Hasta"
          type="date"
          value={hasta}
          onChange={(e) => cambiar(setHasta)(e.target.value)}
        />
      </div>
      <AvisoError error={devoluciones.error} />
      {devoluciones.isPending ? (
        <Cargando />
      ) : (
        <>
          <Tabla
            titulo="Devoluciones y cambios"
            columnas={columnas}
            filas={devoluciones.data?.results ?? []}
            claveFila={(d) => d.id}
            vacio="No hay devoluciones con estos filtros."
          />
          <Paginas
            pagina={pagina}
            total={devoluciones.data?.count ?? 0}
            porPagina={POR_PAGINA}
            alCambiar={setPagina}
          />
        </>
      )}
      <p className={estilos.ayuda}>Las devoluciones y los cambios se registran desde la caja.</p>
    </div>
  )
}
