import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import {
  limitesMes,
  mesDe,
  usePersonal,
  type ReporteCaja,
  type TurnoReporte,
} from '../../admin/finanzas'
import { api, datos } from '../../api/cliente'
import { AvisoError } from '../../componentes/AvisoError'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { EtiquetaEstado } from '../../componentes/EtiquetaEstado'
import { Selector } from '../../componentes/Selector'
import { Tabla, type Columna } from '../../componentes/Tabla'
import estilos from '../../estilos/pantallas.module.css'
import { NOMBRE_METODO } from '../../caja/api'
import { formatearFechaHora } from '../../utilidades/fechas'
import { formatearPesos } from '../../utilidades/pesos'

const diferencia = (t: TurnoReporte) => {
  if (t.diferencia === null) return '—'
  const n = Number(t.diferencia)
  if (n === 0) return 'Cuadró'
  return `${n > 0 ? 'Sobran' : 'Faltan'} ${formatearPesos(String(Math.abs(n)))}`
}

/** A13. Turnos de caja de todos los vendedores, con sus diferencias y notas de cierre. */
export function Turnos() {
  const inicial = limitesMes(mesDe())
  const [desde, setDesde] = useState(inicial.desde)
  const [hasta, setHasta] = useState(inicial.hasta)
  const [usuario, setUsuario] = useState('')
  const personal = usePersonal()
  const query = { desde, hasta, ...(usuario ? { usuario } : {}) }
  const reporte = useQuery({
    queryKey: ['admin', 'reporte', 'caja', query],
    queryFn: async () =>
      (await datos(
        api.GET('/api/v1/reportes/caja/', { params: { query: query as never } }),
      )) as unknown as ReporteCaja,
    enabled: Boolean(desde && hasta),
  })
  const r = reporte.data
  const columnas: Columna<TurnoReporte>[] = [
    { clave: 'turno', titulo: 'Turno', celda: (t) => `N.º ${t.turno}` },
    { clave: 'usuario', titulo: 'Vendedor', celda: (t) => t.usuario },
    {
      clave: 'horario',
      titulo: 'Horario',
      celda: (t) => (
        <>
          {formatearFechaHora(t.fecha_apertura)}
          <div className={estilos.detalle}>
            {t.fecha_cierre ? `hasta ${formatearFechaHora(t.fecha_cierre)}` : 'sigue abierto'}
          </div>
        </>
      ),
    },
    {
      clave: 'cobros',
      titulo: 'Cobros',
      celda: (t) =>
        Object.entries(t.cobros_por_metodo)
          .map(([m, v]) => `${NOMBRE_METODO[m] ?? m} ${formatearPesos(v)}`)
          .join(' · ') || '—',
    },
    {
      clave: 'esperado',
      titulo: 'Efectivo esperado',
      alinear: 'num',
      celda: (t) => formatearPesos(t.efectivo_esperado),
    },
    {
      clave: 'contado',
      titulo: 'Contado',
      alinear: 'num',
      celda: (t) => formatearPesos(t.efectivo_contado),
    },
    { clave: 'diferencia', titulo: 'Diferencia', celda: diferencia },
    {
      clave: 'estado',
      titulo: 'Estado',
      celda: (t) => (
        <EtiquetaEstado
          tipo="turno"
          estado={t.estado}
          conDiferencia={t.diferencia !== null && Number(t.diferencia) !== 0}
        />
      ),
    },
    { clave: 'nota', titulo: 'Nota de cierre', celda: (t) => t.nota_cierre || '—' },
  ]
  return (
    <div className={estilos.pagina}>
      <h1 className={estilos.titulo}>Turnos de caja</h1>
      <div className={estilos.filtros}>
        <Campo
          etiqueta="Desde"
          type="date"
          value={desde}
          onChange={(e) => setDesde(e.target.value)}
        />
        <Campo
          etiqueta="Hasta"
          type="date"
          value={hasta}
          onChange={(e) => setHasta(e.target.value)}
        />
        <Selector
          etiqueta="Vendedor"
          vacia="Todos"
          value={usuario}
          onChange={(e) => setUsuario(e.target.value)}
          opciones={(personal.data ?? []).map((u) => ({ valor: String(u.id), texto: u.username }))}
        />
      </div>
      <AvisoError error={reporte.error} />
      {reporte.isPending && <Cargando />}
      {r && (
        <>
          <div className={estilos.indicadores}>
            <div className={estilos.indicador}>
              <span>Turnos</span>
              <strong>{r.totales.turnos}</strong>
              <span>{r.totales.abiertos} abiertos</span>
            </div>
            <div className={estilos.indicador}>
              <span>Con diferencia</span>
              <strong>{r.totales.turnos_con_diferencia}</strong>
            </div>
            <div className={estilos.indicador}>
              <span>Faltantes</span>
              <strong>{formatearPesos(r.totales.faltantes)}</strong>
            </div>
            <div className={estilos.indicador}>
              <span>Sobrantes</span>
              <strong>{formatearPesos(r.totales.sobrantes)}</strong>
            </div>
          </div>
          <Tabla
            titulo="Turnos de caja"
            columnas={columnas}
            filas={r.turnos}
            claveFila={(t) => t.turno}
            vacio="No hubo turnos en estas fechas."
          />
        </>
      )}
    </div>
  )
}
