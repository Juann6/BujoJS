import { useMutation } from '@tanstack/react-query'
import { CreditCard, MessageCircle } from 'lucide-react'
import { useEffect } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router'

import { api, datos } from '../../api/cliente'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Cargando } from '../../componentes/Cargando'
import { EtiquetaEstado } from '../../componentes/EtiquetaEstado'
import { useConfiguracion, usePedido, type Venta } from '../../tienda/api'
import { estaPagado, formatearHora, pagoPendiente } from '../../tienda/pedido'
import { correoDelPedido, olvidarPedidoActual } from '../../tienda/pedidosGuardados'
import { formatearMinutos, useSegundosRestantes } from '../../tienda/tiempo'
import { irAFuera } from '../../utilidades/navegador'
import { enlaceWhatsApp } from '../../utilidades/whatsapp'
import estilos from './Compra.module.css'
import { ResumenPedido } from './componentes/ResumenPedido'
import t from './componentes/Tienda.module.css'

/** Mientras el personal confirma el costo del envío, se vuelve a consultar cada 20 s. */
const REVISAR_ENVIO_MS = 20_000

/** T6: reserva con cuenta regresiva y enlace a la pasarela. */
export function Pago() {
  const [parametros] = useSearchParams()
  const codigo = parametros.get('pedido') ?? ''
  const pedido = usePedido(codigo, {
    refrescar: (p) =>
      p && p.estado === 'PENDIENTE_PAGO' && p.envio_por_confirmar ? REVISAR_ENVIO_MS : false,
  })

  if (!codigo) return <Navigate replace to="/carrito" />
  if (pedido.isPending) return <Cargando texto="Cargando tu pedido…" />
  if (pedido.isError) {
    return <AvisoError error={pedido.error} reintentar={() => void pedido.refetch()} />
  }
  if (!pedido.data) {
    return (
      <div className={t.vacio}>
        <h1 className={t.tituloPagina}>No encontramos este pedido</h1>
        <p>Consúltalo con el código del pedido y el correo con que lo hiciste.</p>
        <Link to="/seguimiento">Seguir mi pedido</Link>
      </div>
    )
  }
  if (estaPagado(pedido.data)) {
    return <Navigate replace to={`/pedido/${encodeURIComponent(pedido.data.codigo)}`} />
  }
  return <Reserva pedido={pedido.data} />
}

function Reserva({ pedido }: { pedido: Venta }) {
  const navegar = useNavigate()
  const configuracion = useConfiguracion()
  const segundos = useSegundosRestantes(pedido.reserva_vence_en)
  const vencida =
    pedido.estado === 'VENCIDA' || (pedido.estado === 'PENDIENTE_PAGO' && segundos === 0)
  const pago = pagoPendiente(pedido)

  useEffect(() => {
    if (vencida) olvidarPedidoActual()
  }, [vencida])

  const cobro = useMutation({
    mutationFn: () =>
      datos(
        api.POST('/api/v1/pedidos/{id}/pagar/', {
          params: { path: { id: pedido.id } },
          body: {
            referencia: pedido.codigo,
            correo: correoDelPedido(pedido.codigo) ?? pedido.email_cliente,
          },
        }),
      ),
    onSuccess: (respuesta) => irAFuera(respuesta.url_pago),
  })

  if (vencida) {
    return (
      <div className={t.pagina}>
        <h1 className={t.tituloPagina}>Tu reserva venció</h1>
        <div className={t.tarjetaBlanca}>
          <p>
            Pasó el tiempo para pagar el pedido {pedido.codigo} y las prendas se liberaron. Tu
            carrito sigue guardado: puedes hacer el pedido de nuevo con las que sigan disponibles.
          </p>
          <Boton tamano="grande" anchoCompleto onClick={() => navegar('/compra/datos')}>
            Volver a intentarlo
          </Boton>
          <Link to="/carrito">Revisar el carrito</Link>
        </div>
      </div>
    )
  }

  if (pedido.estado !== 'PENDIENTE_PAGO') {
    return (
      <div className={t.pagina}>
        <h1 className={t.tituloPagina}>Pedido {pedido.codigo}</h1>
        <EtiquetaEstado tipo="venta" estado={pedido.estado} />
        <p>Este pedido no se puede pagar.</p>
        <Link to={`/pedido/${encodeURIComponent(pedido.codigo)}`}>Ver el pedido</Link>
      </div>
    )
  }

  const whatsapp = configuracion.data?.whatsapp_tienda
    ? enlaceWhatsApp(
        configuracion.data.whatsapp_tienda,
        `Hola, quiero confirmar el costo del envío de mi pedido ${pedido.codigo}.`,
      )
    : null

  return (
    <div className={t.pagina}>
      <div>
        <h1 className={t.tituloPagina}>Paga tu pedido</h1>
        <p className="muted">Paso 2 de 2</p>
      </div>
      <div className={estilos.distribucion}>
        <div className={estilos.columna}>
          {segundos !== null && (
            <div className={estilos.reloj} role="timer" aria-live="off">
              <span>Tus prendas están apartadas por</span>
              <strong>{formatearMinutos(segundos)}</strong>
              <span>
                Si no pagas antes de las {formatearHora(pedido.reserva_vence_en)}, se liberan para
                otros clientes.
              </span>
            </div>
          )}

          {pedido.envio_por_confirmar && (
            <Aviso>
              <p>
                <strong>Estamos confirmando el costo del envío.</strong>
              </p>
              <p>{pedido.mensaje_envio}</p>
              {whatsapp && (
                <a href={whatsapp} target="_blank" rel="noreferrer">
                  <MessageCircle size={16} aria-hidden="true" /> Escribir por WhatsApp
                </a>
              )}
              <p>Cuando lo confirmemos, esta página se actualiza y podrás pagar.</p>
            </Aviso>
          )}

          <section className={t.tarjetaBlanca} aria-labelledby="titulo-pedido">
            <div className={t.cabeceraSeccion}>
              <h2 id="titulo-pedido" className={estilos.subtitulo}>
                Pedido N.º {pedido.codigo}
              </h2>
              <EtiquetaEstado tipo="venta" estado={pedido.estado} />
            </div>
            <ResumenPedido pedido={pedido} conDetalles />
            {pago && (
              <p className="muted">
                Referencia de pago: <span className={estilos.referencia}>{pago.referencia}</span>
              </p>
            )}
          </section>
        </div>

        <aside className={t.tarjetaBlanca} aria-label="Pagar">
          <AvisoError error={cobro.error} />
          <Boton
            tamano="grande"
            anchoCompleto
            icono={<CreditCard size={20} aria-hidden="true" />}
            cargando={cobro.isPending || cobro.isSuccess}
            disabled={pedido.envio_por_confirmar}
            onClick={() => cobro.mutate()}
          >
            Pagar ahora
          </Boton>
          <p className="muted">
            Te llevamos a la pasarela de pago segura (tarjeta, PSE o Nequi). Al terminar vuelves
            aquí.
          </p>
          <Link to="/catalogo" className={t.enlaceBoton}>
            Seguir mirando (la reserva sigue)
          </Link>
        </aside>
      </div>
    </div>
  )
}
