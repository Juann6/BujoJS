import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router'

import { api, datos } from '../../api/cliente'
import { useTurno, type VentaCaja } from '../../caja/api'
import { guardarVentaActual } from '../../caja/ventaActual'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Cargando } from '../../componentes/Cargando'
import { EtiquetaEstado } from '../../componentes/EtiquetaEstado'
import { Tabla, type Columna } from '../../componentes/Tabla'
import { useSesion } from '../../sesion/contexto'
import { formatearHora, unidades } from '../../tienda/pedido'
import { formatearPesos } from '../../utilidades/pesos'
import estilos from '../../estilos/pantallas.module.css'

/** Fecha local "2026-12-24" de una fecha ISO (el filtro desde= de la API es por día). */
function diaLocal(iso: string): string {
  return new Date(iso).toLocaleDateString('en-CA')
}

/** C5. Ventas de este turno. No muestra totales por método: el cierre es ciego. */
export function VentasTurno() {
  const { usuario } = useSesion()
  const turno = useTurno().data
  const navegar = useNavigate()
  const apertura = turno?.fecha_apertura ?? ''
  const ventas = useQuery({
    queryKey: ['caja', 'ventas-turno', turno?.id],
    queryFn: () =>
      datos(
        api.GET('/api/v1/ventas/', {
          params: {
            query: {
              canal: 'TIENDA',
              vendedor: usuario?.id,
              desde: diaLocal(apertura),
              tamano: 100,
            },
          },
        }),
      ),
    enabled: Boolean(turno && usuario),
    select: (pagina) => pagina.results.filter((v) => new Date(v.fecha_venta) >= new Date(apertura)),
  })

  function seguir(venta: VentaCaja) {
    if (usuario) guardarVentaActual(usuario.username, venta.id)
    void navegar('/caja')
  }

  const columnas: Columna<VentaCaja>[] = [
    { clave: 'hora', titulo: 'Hora', celda: (v) => formatearHora(v.fecha_venta) },
    { clave: 'id', titulo: 'Venta', celda: (v) => `N.º ${v.id}` },
    { clave: 'productos', titulo: 'Productos', alinear: 'num', celda: (v) => unidades(v) },
    {
      clave: 'total',
      titulo: 'Total',
      alinear: 'num',
      celda: (v) => formatearPesos(v.total_venta),
    },
    {
      clave: 'estado',
      titulo: 'Estado',
      celda: (v) => <EtiquetaEstado tipo="venta" estado={v.estado} />,
    },
    {
      clave: 'accion',
      titulo: 'Acción',
      celda: (v) =>
        v.estado === 'ABIERTA' ? (
          <Boton variante="secundario" onClick={() => seguir(v)}>
            Seguir esta venta
          </Boton>
        ) : v.estado === 'CANCELADA' ? (
          v.motivo_cancelacion
        ) : (
          <Link to={`/caja/recibo/${v.id}`}>Ver recibo</Link>
        ),
    },
  ]

  return (
    <div className={estilos.pagina}>
      <h1 className={estilos.titulo}>Ventas del turno</h1>
      {ventas.isPending ? (
        <Cargando />
      ) : ventas.isError ? (
        <AvisoError error={ventas.error} reintentar={() => void ventas.refetch()} />
      ) : (
        <Tabla
          titulo="Ventas de este turno"
          columnas={columnas}
          filas={ventas.data}
          claveFila={(v) => v.id}
          vacio="Todavía no hay ventas en este turno."
        />
      )}
    </div>
  )
}
