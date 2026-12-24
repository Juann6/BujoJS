import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import {
  descargarCsv,
  mesDe,
  nombreMes,
  type EstadoMes,
  type ReporteEstadoResultados,
} from '../../admin/finanzas'
import { api, datos } from '../../api/cliente'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import estilos from '../../estilos/pantallas.module.css'
import { formatearPesos } from '../../utilidades/pesos'

type Fila = {
  clave: string
  concepto: string
  actual: string
  anterior: string
  negativo?: boolean
  total?: boolean
  nota?: string
}

/** Arma las filas del estado con los valores tal como los calcula la API (sin recalcular). */
function filas(actual: EstadoMes, anterior: EstadoMes): Fila[] {
  const deAnterior = <T extends { categoria: string }>(lista: T[], categoria: string) =>
    lista.find((x) => x.categoria === categoria)
  const categorias = [
    ...new Set([
      ...actual.ventas_por_categoria.map((c) => c.categoria),
      ...anterior.ventas_por_categoria.map((c) => c.categoria),
    ]),
  ]
  const gastos = [
    ...new Set([
      ...actual.gastos_por_categoria.map((g) => g.categoria),
      ...anterior.gastos_por_categoria.map((g) => g.categoria),
    ]),
  ]
  return [
    ...categorias.map((c) => ({
      clave: `venta-${c}`,
      concepto: `Ventas de ${c.toLowerCase()}`,
      actual: deAnterior(actual.ventas_por_categoria, c)?.ventas_netas ?? '0',
      anterior: deAnterior(anterior.ventas_por_categoria, c)?.ventas_netas ?? '0',
    })),
    {
      clave: 'ventas_netas',
      concepto: 'Total ventas netas',
      actual: actual.ventas_netas,
      anterior: anterior.ventas_netas,
      total: true,
      nota: `Ventas brutas ${formatearPesos(actual.ventas_brutas)} menos devoluciones ${formatearPesos(actual.devoluciones)}`,
    },
    {
      clave: 'envios',
      concepto: 'Ingresos por envíos',
      actual: actual.ingresos_envios,
      anterior: anterior.ingresos_envios,
    },
    {
      clave: 'ingresos',
      concepto: 'Ingresos totales',
      actual: actual.ingresos_totales,
      anterior: anterior.ingresos_totales,
      total: true,
    },
    {
      clave: 'costo',
      concepto: 'Costo de ventas',
      actual: actual.costo_ventas,
      anterior: anterior.costo_ventas,
      negativo: true,
    },
    {
      clave: 'utilidad_bruta',
      concepto: `Utilidad bruta · margen ${Number(actual.margen_bruto_porcentaje)} %`,
      actual: actual.utilidad_bruta,
      anterior: anterior.utilidad_bruta,
      total: true,
    },
    ...gastos.map((g) => {
      const fila =
        deAnterior(actual.gastos_por_categoria, g) ?? deAnterior(anterior.gastos_por_categoria, g)
      return {
        clave: `gasto-${g}`,
        concepto: fila?.es_nomina ? `${g} (nómina)` : g,
        actual: deAnterior(actual.gastos_por_categoria, g)?.total ?? '0',
        anterior: deAnterior(anterior.gastos_por_categoria, g)?.total ?? '0',
        negativo: true,
      }
    }),
    {
      clave: 'total_gastos',
      concepto: 'Total gastos operacionales',
      actual: actual.total_gastos,
      anterior: anterior.total_gastos,
      negativo: true,
      total: true,
    },
    {
      clave: 'utilidad_operacional',
      concepto: `Utilidad operacional · margen ${Number(actual.margen_operacional_porcentaje)} %`,
      actual: actual.utilidad_operacional,
      anterior: anterior.utilidad_operacional,
      total: true,
    },
  ]
}

const monto = (valor: string, negativo?: boolean) =>
  negativo && Number(valor) !== 0 ? `−${formatearPesos(valor)}` : formatearPesos(valor)

/**
 * A16. Estado de resultados de un mes (sin IVA) comparado con el mes anterior. Los totales los
 * calcula la API; la pantalla no suma nada. Los gastos de nómina solo los ve el administrador.
 */
export function EstadoResultados() {
  const [mes, setMes] = useState(mesDe())
  const reporte = useQuery({
    queryKey: ['admin', 'reporte', 'estado-resultados', mes],
    queryFn: async () =>
      (await datos(
        api.GET('/api/v1/reportes/estado-resultados/', { params: { query: { mes } } }),
      )) as unknown as ReporteEstadoResultados,
    enabled: /^\d{4}-\d{2}$/.test(mes),
  })
  const r = reporte.data
  const lista = r ? filas(r.actual, r.mes_anterior) : []

  return (
    <div className={estilos.pagina}>
      <div className={estilos.encabezado}>
        <div>
          <h1 className={estilos.titulo}>Estado de resultados</h1>
          <p className={estilos.ayuda}>
            {nombreMes(mes)} · sin IVA · los gastos de nómina solo los ve el administrador
          </p>
        </div>
        <div className={estilos.acciones}>
          <Campo etiqueta="Mes" type="month" value={mes} onChange={(e) => setMes(e.target.value)} />
          <Boton
            variante="secundario"
            disabled={!r}
            onClick={() =>
              r &&
              descargarCsv(`estado-resultados-${r.mes}.csv`, [
                ['Concepto', nombreMes(r.mes), nombreMes(r.mes_anterior.mes)],
                ...lista.map((f) => [
                  f.concepto,
                  f.negativo ? -Number(f.actual) : Number(f.actual),
                  f.negativo ? -Number(f.anterior) : Number(f.anterior),
                ]),
              ])
            }
          >
            Descargar
          </Boton>
        </div>
      </div>
      <AvisoError error={reporte.error} reintentar={() => void reporte.refetch()} />
      {reporte.isPending && <Cargando />}
      {r && (
        <section className={estilos.tarjeta}>
          <table className={estilos.rejilla}>
            <caption className="solo-lectores">Estado de resultados de {nombreMes(r.mes)}</caption>
            <thead>
              <tr>
                <th scope="col">Concepto</th>
                <th scope="col" className="num">
                  {nombreMes(r.mes)}
                </th>
                <th scope="col" className="num">
                  {nombreMes(r.mes_anterior.mes)}
                </th>
              </tr>
            </thead>
            <tbody>
              {lista.map((f) => (
                <tr key={f.clave} className={f.total ? estilos.filaTotal : undefined}>
                  <th scope="row">
                    {f.concepto}
                    {f.nota && <div className={estilos.detalle}>{f.nota}</div>}
                  </th>
                  <td className="num" data-testid={`actual-${f.clave}`}>
                    {monto(f.actual, f.negativo)}
                  </td>
                  <td className="num">{monto(f.anterior, f.negativo)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className={estilos.ayuda}>
            Una venta cuenta en el mes en que se pagó y una devolución en el mes en que se confirmó.
            El costo de ventas es el costo promedio de cada prenda al venderla.
          </p>
        </section>
      )}
    </div>
  )
}
