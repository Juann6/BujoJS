import { useQuery } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import {
  hoyIso,
  nombreVariacion,
  useReporteInventario,
  type ReporteGanancia,
  type ReporteVentas,
} from '../../admin/api'
import { api, datos } from '../../api/cliente'
import { AvisoError } from '../../componentes/AvisoError'
import { Cargando } from '../../componentes/Cargando'
import { EtiquetaEstado } from '../../componentes/EtiquetaEstado'
import { Selector } from '../../componentes/Selector'
import { Tabla } from '../../componentes/Tabla'
import estilos from '../../estilos/pantallas.module.css'
import { formatearPesos } from '../../utilidades/pesos'

type Periodo = 'mes' | 'hoy' | '30'

function rango(periodo: Periodo): { desde: string; hasta: string } {
  const hoy = new Date()
  const hasta = hoyIso(hoy)
  if (periodo === 'hoy') return { desde: hasta, hasta }
  if (periodo === '30') return { desde: hoyIso(new Date(hoy.getTime() - 29 * 86_400_000)), hasta }
  return { desde: hoyIso(new Date(hoy.getFullYear(), hoy.getMonth(), 1)), hasta }
}

/** A1. Indicadores del periodo, pedidos por despachar y productos con poco stock. */
export function Inicio() {
  const [periodo, setPeriodo] = useState<Periodo>('mes')
  const fechas = rango(periodo)
  const ventas = useQuery({
    queryKey: ['admin', 'reporte', 'ventas', fechas],
    queryFn: async () =>
      (await datos(
        api.GET('/api/v1/reportes/ventas/', { params: { query: fechas } }),
      )) as unknown as ReporteVentas,
  })
  const ganancia = useQuery({
    queryKey: ['admin', 'reporte', 'ganancia', fechas],
    queryFn: async () =>
      (await datos(
        api.GET('/api/v1/reportes/ganancia/', { params: { query: fechas } }),
      )) as unknown as ReporteGanancia,
  })
  const inventario = useReporteInventario()
  const pedidos = useQuery({
    queryKey: ['admin', 'pedidos-por-despachar'],
    queryFn: () =>
      datos(
        api.GET('/api/v1/ventas/', {
          params: { query: { canal: 'ONLINE', estado: 'PAGADA', tamano: 5 } },
        }),
      ),
  })
  const error = ventas.error ?? ganancia.error ?? inventario.error ?? pedidos.error

  return (
    <div className={estilos.pagina}>
      <div className={estilos.encabezado}>
        <h1 className={estilos.titulo}>Inicio</h1>
        <div className={estilos.acciones}>
          <Selector
            etiqueta="Periodo"
            value={periodo}
            onChange={(e) => setPeriodo(e.target.value as Periodo)}
            opciones={[
              { valor: 'mes', texto: 'Este mes' },
              { valor: 'hoy', texto: 'Hoy' },
              { valor: '30', texto: 'Últimos 30 días' },
            ]}
          />
          <Link to="/admin/productos/nuevo" className={estilos.enlaceBoton}>
            <Plus size={18} aria-hidden /> Nuevo producto
          </Link>
        </div>
      </div>
      <AvisoError error={error} />
      <div className={estilos.indicadores}>
        <Indicador
          titulo="Ventas"
          valor={ventas.data && formatearPesos(ventas.data.totales.total_vendido)}
          nota="Tienda y en línea"
        />
        <Indicador
          titulo="Ganancia bruta"
          valor={ganancia.data && formatearPesos(ganancia.data.totales.ganancia)}
          nota={ganancia.data && `Margen ${Number(ganancia.data.totales.margen_porcentaje)} %`}
        />
        <Indicador
          titulo="Pedidos por despachar"
          valor={pedidos.data && String(pedidos.data.count)}
          nota="Pedidos en línea pagados"
        />
        <Indicador
          titulo="Productos con poco stock"
          valor={inventario.data && String(inventario.data.poco_stock.length)}
          nota={inventario.data && `Menos de ${inventario.data.umbral} disponibles`}
        />
      </div>
      <div className={estilos.dosColumnas}>
        <section className={estilos.tarjeta} aria-label="Pedidos en línea por despachar">
          <div className={estilos.encabezado}>
            <h2 className={estilos.subtitulo}>Pedidos en línea por despachar</h2>
            <Link to="/caja/pedidos">Ver todos</Link>
          </div>
          {pedidos.isPending ? (
            <Cargando />
          ) : (
            <Tabla
              titulo="Pedidos por despachar"
              filas={pedidos.data?.results ?? []}
              claveFila={(v) => v.id}
              vacio="No hay pedidos por despachar."
              columnas={[
                { clave: 'codigo', titulo: 'Pedido', celda: (v) => v.codigo },
                { clave: 'cliente', titulo: 'Cliente', celda: (v) => v.nombre_cliente },
                {
                  clave: 'estado',
                  titulo: 'Estado',
                  celda: (v) => <EtiquetaEstado tipo="venta" estado={v.estado} />,
                },
                {
                  clave: 'total',
                  titulo: 'Total',
                  alinear: 'num',
                  celda: (v) => formatearPesos(v.total_venta),
                },
              ]}
            />
          )}
        </section>
        <section className={estilos.tarjeta} aria-label="Poco stock">
          <div className={estilos.encabezado}>
            <h2 className={estilos.subtitulo}>Poco stock</h2>
            <Link to="/admin/inventario">Ir a inventario</Link>
          </div>
          {inventario.isPending ? (
            <Cargando />
          ) : (
            <Tabla
              titulo="Variaciones con poco stock"
              filas={(inventario.data?.poco_stock ?? []).slice(0, 8)}
              claveFila={(f) => f.variacion}
              vacio="Ningún producto con poco stock."
              columnas={[
                {
                  clave: 'nombre',
                  titulo: 'Variación',
                  celda: (f) =>
                    nombreVariacion({
                      producto_nombre: f.producto,
                      color_nombre: f.color,
                      talla_nombre: f.talla,
                    }),
                },
                { clave: 'stock', titulo: 'Stock', alinear: 'num', celda: (f) => f.stock },
                {
                  clave: 'disp',
                  titulo: 'Disponibles',
                  alinear: 'num',
                  celda: (f) => f.disponibles,
                },
              ]}
            />
          )}
        </section>
      </div>
    </div>
  )
}

function Indicador({
  titulo,
  valor,
  nota,
}: {
  titulo: string
  valor?: string
  nota?: string | false
}) {
  return (
    <div className={estilos.indicador}>
      <span>{titulo}</span>
      <strong>{valor ?? '…'}</strong>
      {nota && <span className={estilos.ayuda}>{nota}</span>}
    </div>
  )
}
