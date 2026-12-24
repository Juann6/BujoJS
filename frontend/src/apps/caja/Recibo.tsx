import { Printer, ScanBarcode } from 'lucide-react'
import { Link, useLocation, useParams } from 'react-router'

import { detalleDe, NOMBRE_METODO, useVentaCaja } from '../../caja/api'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Cargando } from '../../componentes/Cargando'
import { useConfiguracion } from '../../tienda/api'
import { aCentavos } from '../../utilidades/dinero'
import { formatearFechaHora } from '../../utilidades/fechas'
import { useFocoInicial } from '../../utilidades/foco'
import { formatearPesos } from '../../utilidades/pesos'
import estilos from '../../estilos/pantallas.module.css'
import type { EfectivoRecibido } from './Cobro'
import recibo from './Recibo.module.css'

/** C4. Recibo para la impresora térmica de 80 mm (window.print con su hoja de estilos). */
export function Recibo() {
  const { id } = useParams()
  const idVenta = Number(id)
  const venta = useVentaCaja(Number.isInteger(idVenta) && idVenta > 0 ? idVenta : null)
  const configuracion = useConfiguracion()
  const efectivo = useLocation().state as EfectivoRecibido | null
  const imprimir = useFocoInicial<HTMLButtonElement>(venta.isSuccess)

  if (venta.isPending) return <Cargando />
  if (venta.isError) {
    return <AvisoError error={venta.error} reintentar={() => void venta.refetch()} />
  }
  const v = venta.data
  const pagos = v.pagos.filter((p) => p.estado === 'CONFIRMADO')

  return (
    <div className={`${estilos.pagina} ${estilos.angosta}`}>
      <div className={`${estilos.encabezado} ${recibo.noImprimir}`}>
        <h1 className={estilos.titulo}>Venta N.º {v.id} cobrada</h1>
      </div>
      {efectivo && aCentavos(efectivo.cambio) > 0 && (
        <div className={`${estilos.cambio} ${recibo.noImprimir}`} role="status">
          <span>Cambio para el cliente</span>
          <strong>{formatearPesos(efectivo.cambio)}</strong>
        </div>
      )}
      <div className={`${estilos.acciones} ${recibo.noImprimir}`}>
        <Boton
          ref={imprimir}
          icono={<Printer size={18} aria-hidden />}
          onClick={() => window.print()}
        >
          Imprimir recibo
        </Boton>
        <Link to="/caja" className={recibo.enlaceBoton}>
          <ScanBarcode size={18} aria-hidden /> Nueva venta
        </Link>
      </div>

      <article className={recibo.recibo} aria-label="Recibo">
        <header className={recibo.centro}>
          <strong className={recibo.tienda}>Tienda Búho</strong>
          {configuracion.data?.whatsapp_tienda && (
            <span>WhatsApp {configuracion.data.whatsapp_tienda}</span>
          )}
          <span>
            Venta N.º {v.id} · {v.codigo}
          </span>
          <span>{formatearFechaHora(v.fecha_pago ?? v.fecha_venta)}</span>
          {v.vendedor && <span>Atendió: {v.vendedor}</span>}
        </header>
        <table className={recibo.tabla}>
          <caption className="solo-lectores">Productos</caption>
          <thead>
            <tr>
              <th scope="col">Producto</th>
              <th scope="col" className="num">
                Valor
              </th>
            </tr>
          </thead>
          <tbody>
            {v.detalles.map((d) => (
              <tr key={d.id}>
                <td>
                  {d.cantidad} × {d.producto}
                  {detalleDe(d.color, d.talla) && <> ({detalleDe(d.color, d.talla)})</>}
                  {aCentavos(d.descuento_manual) > 0 && (
                    <span className={recibo.nota}>
                      Descuento −{formatearPesos(d.descuento_manual)}
                    </span>
                  )}
                </td>
                <td className="num">{formatearPesos(d.subtotal)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <dl className={recibo.totales}>
          <dt>Subtotal sin IVA</dt>
          <dd>{formatearPesos(v.subtotal)}</dd>
          <dt>IVA</dt>
          <dd>{formatearPesos(v.total_iva)}</dd>
          <dt className={recibo.fuerte}>Total</dt>
          <dd className={recibo.fuerte}>{formatearPesos(v.total_venta)}</dd>
          {pagos.map((p) => (
            <Pago key={p.id} metodo={p.metodo} monto={p.monto} />
          ))}
          {efectivo && aCentavos(efectivo.cambio) > 0 && (
            <>
              <dt>Efectivo recibido</dt>
              <dd>{formatearPesos(efectivo.recibido)}</dd>
              <dt>Cambio</dt>
              <dd>{formatearPesos(efectivo.cambio)}</dd>
            </>
          )}
        </dl>
        <p className={recibo.centro}>
          Cambios y devoluciones hasta {configuracion.data?.dias_devolucion ?? 30} días con este
          recibo. ¡Gracias por tu compra!
        </p>
      </article>
    </div>
  )
}

function Pago({ metodo, monto }: { metodo: string; monto: string }) {
  return (
    <>
      <dt>{NOMBRE_METODO[metodo] ?? metodo}</dt>
      <dd>{formatearPesos(monto)}</dd>
    </>
  )
}
