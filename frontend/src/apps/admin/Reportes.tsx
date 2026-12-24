import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { hoyIso } from '../../admin/api'
import {
  descargarCsv,
  NOMBRE_ORIGEN,
  type FilaGanancia,
  type FilaMasVendido,
  type ReporteGananciaCompleto,
  type ReporteVentasCompleto,
} from '../../admin/finanzas'
import { api, datos } from '../../api/cliente'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { Selector } from '../../componentes/Selector'
import { Tabla } from '../../componentes/Tabla'
import estilos from '../../estilos/pantallas.module.css'
import { formatearFecha } from '../../utilidades/fechas'
import { formatearPesos } from '../../utilidades/pesos'

type Pestana = 'ventas' | 'mas-vendidos' | 'ganancia'
const PESTANAS: { valor: Pestana; texto: string }[] = [
  { valor: 'ventas', texto: 'Ventas' },
  { valor: 'mas-vendidos', texto: 'Más vendidos' },
  { valor: 'ganancia', texto: 'Ganancia' },
]

/** A17. Ventas por canal, origen y periodo; más vendidos; ganancia por producto o categoría. */
export function Reportes() {
  const hoy = new Date()
  const [desde, setDesde] = useState(hoyIso(new Date(hoy.getFullYear(), hoy.getMonth(), 1)))
  const [hasta, setHasta] = useState(hoyIso(hoy))
  const [pestana, setPestana] = useState<Pestana>('ventas')
  const fechas = { desde, hasta }
  return (
    <div className={estilos.pagina}>
      <h1 className={estilos.titulo}>Reportes</h1>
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
      </div>
      <div className={estilos.pestanas} role="tablist" aria-label="Reportes">
        {PESTANAS.map((p) => (
          <button
            key={p.valor}
            type="button"
            role="tab"
            aria-selected={pestana === p.valor}
            className={estilos.pestana}
            onClick={() => setPestana(p.valor)}
          >
            {p.texto}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        {pestana === 'ventas' && <Ventas fechas={fechas} />}
        {pestana === 'mas-vendidos' && <MasVendidos fechas={fechas} />}
        {pestana === 'ganancia' && <Ganancia fechas={fechas} />}
      </div>
    </div>
  )
}

type Fechas = { desde: string; hasta: string }

function Ventas({ fechas }: { fechas: Fechas }) {
  const [agrupar, setAgrupar] = useState<'dia' | 'mes'>('dia')
  const reporte = useQuery({
    queryKey: ['admin', 'reporte', 'ventas', fechas, agrupar],
    queryFn: async () =>
      (await datos(
        api.GET('/api/v1/reportes/ventas/', { params: { query: { ...fechas, agrupar } } }),
      )) as unknown as ReporteVentasCompleto,
  })
  if (reporte.isPending) return <Cargando />
  if (reporte.isError) return <AvisoError error={reporte.error} />
  const r = reporte.data
  return (
    <>
      <div className={estilos.indicadores}>
        <div className={estilos.indicador}>
          <span>Ventas</span>
          <strong>{r.totales.numero_ventas}</strong>
        </div>
        <div className={estilos.indicador}>
          <span>Vendido</span>
          <strong>{formatearPesos(r.totales.total_vendido)}</strong>
        </div>
        <div className={estilos.indicador}>
          <span>Devoluciones</span>
          <strong>{formatearPesos(r.totales.devoluciones)}</strong>
        </div>
        <div className={estilos.indicador}>
          <span>Neto</span>
          <strong>{formatearPesos(r.totales.neto)}</strong>
        </div>
        <div className={estilos.indicador}>
          <span>Ticket promedio</span>
          <strong>{formatearPesos(r.totales.ticket_promedio)}</strong>
        </div>
      </div>
      <div className={estilos.dosColumnas}>
        <section className={estilos.tarjeta} aria-label="Por canal">
          <h2 className={estilos.subtitulo}>Por canal</h2>
          <Tabla
            titulo="Ventas por canal"
            filas={r.por_canal}
            claveFila={(f) => f.canal}
            columnas={[
              {
                clave: 'canal',
                titulo: 'Canal',
                celda: (f) => (f.canal === 'ONLINE' ? 'En línea' : 'Tienda'),
              },
              { clave: 'n', titulo: 'Ventas', alinear: 'num', celda: (f) => f.numero_ventas },
              {
                clave: 'total',
                titulo: 'Vendido',
                alinear: 'num',
                celda: (f) => formatearPesos(f.total_vendido),
              },
            ]}
          />
        </section>
        <section className={estilos.tarjeta} aria-label="Por origen">
          <h2 className={estilos.subtitulo}>Por origen</h2>
          <Tabla
            titulo="Ventas por origen"
            filas={r.por_origen}
            claveFila={(f) => f.origen}
            columnas={[
              {
                clave: 'origen',
                titulo: 'Origen',
                celda: (f) => NOMBRE_ORIGEN[f.origen] ?? f.origen,
              },
              { clave: 'n', titulo: 'Ventas', alinear: 'num', celda: (f) => f.numero_ventas },
              {
                clave: 'total',
                titulo: 'Vendido',
                alinear: 'num',
                celda: (f) => formatearPesos(f.total_vendido),
              },
            ]}
          />
        </section>
      </div>
      <section className={estilos.tarjeta} aria-label="Por periodo">
        <div className={estilos.encabezado}>
          <h2 className={estilos.subtitulo}>Por periodo</h2>
          <Selector
            etiqueta="Agrupar por"
            value={agrupar}
            onChange={(e) => setAgrupar(e.target.value as never)}
            opciones={[
              { valor: 'dia', texto: 'Día' },
              { valor: 'mes', texto: 'Mes' },
            ]}
          />
        </div>
        <Tabla
          titulo="Ventas por periodo"
          filas={r.por_periodo}
          claveFila={(f) => `${f.periodo}-${f.canal}`}
          vacio="No hubo ventas en estas fechas."
          columnas={[
            { clave: 'periodo', titulo: 'Periodo', celda: (f) => formatearFecha(f.periodo) },
            {
              clave: 'canal',
              titulo: 'Canal',
              celda: (f) => (f.canal === 'ONLINE' ? 'En línea' : 'Tienda'),
            },
            { clave: 'n', titulo: 'Ventas', alinear: 'num', celda: (f) => f.numero_ventas },
            {
              clave: 'total',
              titulo: 'Vendido',
              alinear: 'num',
              celda: (f) => formatearPesos(f.total_vendido),
            },
            {
              clave: 'dev',
              titulo: 'Devoluciones',
              alinear: 'num',
              celda: (f) => formatearPesos(f.devoluciones),
            },
          ]}
        />
        <p className={estilos.ayuda}>
          Descuentos manuales en caja: {r.descuentos_manuales.cantidad} por{' '}
          {formatearPesos(r.descuentos_manuales.total)}.
        </p>
      </section>
    </>
  )
}

function MasVendidos({ fechas }: { fechas: Fechas }) {
  const [agrupar, setAgrupar] = useState<'producto' | 'variacion'>('producto')
  const reporte = useQuery({
    queryKey: ['admin', 'reporte', 'mas-vendidos', fechas, agrupar],
    queryFn: async () =>
      (await datos(
        api.GET('/api/v1/reportes/mas-vendidos/', {
          params: { query: { ...fechas, agrupar, limite: 50 } },
        }),
      )) as unknown as { resultados: FilaMasVendido[] },
  })
  const filas = reporte.data?.resultados ?? []
  const nombre = (f: FilaMasVendido) =>
    agrupar === 'variacion'
      ? [f.producto, f.color, f.talla].filter((x) => x && x !== 'Única').join(' · ')
      : f.producto
  return (
    <section className={estilos.tarjeta}>
      <div className={estilos.encabezado}>
        <Selector
          etiqueta="Ver por"
          value={agrupar}
          onChange={(e) => setAgrupar(e.target.value as never)}
          opciones={[
            { valor: 'producto', texto: 'Producto' },
            { valor: 'variacion', texto: 'Variación (color y talla)' },
          ]}
        />
        <Boton
          variante="secundario"
          disabled={filas.length === 0}
          onClick={() =>
            descargarCsv(`mas-vendidos-${fechas.desde}-a-${fechas.hasta}.csv`, [
              ['Producto', 'Vendidas', 'Devueltas', 'Netas', 'Valor vendido'],
              ...filas.map((f) => [
                nombre(f),
                f.unidades_vendidas,
                f.unidades_devueltas,
                f.unidades_vendidas - f.unidades_devueltas,
                f.valor_vendido,
              ]),
            ])
          }
        >
          Descargar
        </Boton>
      </div>
      <AvisoError error={reporte.error} />
      {reporte.isPending ? (
        <Cargando />
      ) : (
        <Tabla
          titulo="Más vendidos"
          filas={filas}
          claveFila={(f) => `${f.variacion ?? f.producto_id ?? f.producto}`}
          vacio="No hubo ventas en estas fechas."
          columnas={[
            { clave: 'nombre', titulo: 'Producto', celda: nombre },
            {
              clave: 'netas',
              titulo: 'Unidades netas',
              alinear: 'num',
              celda: (f) => f.unidades_vendidas - f.unidades_devueltas,
            },
            {
              clave: 'devueltas',
              titulo: 'Devueltas',
              alinear: 'num',
              celda: (f) => f.unidades_devueltas,
            },
            {
              clave: 'valor',
              titulo: 'Valor vendido (con IVA)',
              alinear: 'num',
              celda: (f) => formatearPesos(f.valor_vendido),
            },
          ]}
        />
      )}
    </section>
  )
}

function Ganancia({ fechas }: { fechas: Fechas }) {
  const [agrupar, setAgrupar] = useState<'producto' | 'categoria' | 'dia' | 'mes'>('producto')
  const reporte = useQuery({
    queryKey: ['admin', 'reporte', 'ganancia', fechas, agrupar],
    queryFn: async () =>
      (await datos(
        api.GET('/api/v1/reportes/ganancia/', { params: { query: { ...fechas, agrupar } } }),
      )) as unknown as ReporteGananciaCompleto,
  })
  const r = reporte.data
  const nombre = (f: FilaGanancia) =>
    f.periodo ? formatearFecha(f.periodo) : (f.nombre ?? 'Sin categoría')
  return (
    <section className={estilos.tarjeta}>
      <div className={estilos.encabezado}>
        <Selector
          etiqueta="Ver por"
          value={agrupar}
          onChange={(e) => setAgrupar(e.target.value as never)}
          opciones={[
            { valor: 'producto', texto: 'Producto' },
            { valor: 'categoria', texto: 'Categoría' },
            { valor: 'dia', texto: 'Día' },
            { valor: 'mes', texto: 'Mes' },
          ]}
        />
        {r && (
          <p>
            Ganancia {formatearPesos(r.totales.ganancia)} · margen{' '}
            {Number(r.totales.margen_porcentaje)} %
          </p>
        )}
      </div>
      <AvisoError error={reporte.error} />
      {reporte.isPending ? (
        <Cargando />
      ) : (
        <Tabla
          titulo="Ganancia"
          filas={r?.resultados ?? []}
          claveFila={(f) => `${f.periodo ?? f.id ?? 'sin'}`}
          vacio="No hubo ventas en estas fechas."
          columnas={[
            {
              clave: 'nombre',
              titulo: agrupar === 'categoria' ? 'Categoría' : 'Nombre',
              celda: nombre,
            },
            {
              clave: 'ingresos',
              titulo: 'Ingresos sin IVA',
              alinear: 'num',
              celda: (f) => formatearPesos(f.ingresos_sin_iva),
            },
            {
              clave: 'costo',
              titulo: 'Costo',
              alinear: 'num',
              celda: (f) => formatearPesos(f.costo),
            },
            {
              clave: 'ganancia',
              titulo: 'Ganancia',
              alinear: 'num',
              celda: (f) => formatearPesos(f.ganancia),
            },
            {
              clave: 'margen',
              titulo: 'Margen',
              alinear: 'num',
              celda: (f) => `${Number(f.margen_porcentaje)} %`,
            },
          ]}
        />
      )}
    </section>
  )
}
