import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'

import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Cargando } from '../../componentes/Cargando'
import { EtiquetaEstado } from '../../componentes/EtiquetaEstado'
import { useSesion } from '../../sesion/contexto'
import { usePedido, type Venta } from '../../tienda/api'
import { vaciarCarrito } from '../../tienda/carrito'
import { estaPagado, pagoPendiente } from '../../tienda/pedido'
import { olvidarPedidoActual, pedidoActual } from '../../tienda/pedidosGuardados'
import { formatearFechaHora } from '../../utilidades/fechas'
import estilos from './Compra.module.css'
import { ResumenPedido } from './componentes/ResumenPedido'
import t from './componentes/Tienda.module.css'
import { ConsultaPedido } from './Seguimiento'

/** Al volver de la pasarela, el pago se confirma por el webhook: se consulta cada 4 s por 3 min. */
const ESPERA_PASARELA_MS = 4_000
const ESPERA_MAXIMA_MS = 3 * 60_000

const TITULOS: Record<string, string> = {
  PAGADA: '¡Pago recibido!',
  ENVIADA: 'Tu pedido va en camino',
  ENTREGADA: 'Pedido entregado',
  PENDIENTE_PAGO: 'Esperando tu pago',
  VENCIDA: 'Tu reserva venció',
  CANCELADA: 'Pedido cancelado',
  REQUIERE_REEMBOLSO: 'Estamos revisando tu pago',
  ABIERTA: 'Pedido en proceso',
}

/** T7: pedido confirmado y seguimiento. La pasarela devuelve al cliente aquí. */
export function PedidoConfirmado() {
  const { codigo = '' } = useParams()
  const [desde] = useState(() => Date.now())
  const [correoEscrito, setCorreoEscrito] = useState<string | null>(null)
  const [esperandoPasarela, setEsperandoPasarela] = useState(true)
  useEffect(() => {
    const id = window.setTimeout(() => setEsperandoPasarela(false), ESPERA_MAXIMA_MS)
    return () => window.clearTimeout(id)
  }, [])
  const pedido = usePedido(codigo, {
    correo: correoEscrito,
    refrescar: (p) =>
      p &&
      p.estado === 'PENDIENTE_PAGO' &&
      pagoPendiente(p) &&
      Date.now() - desde < ESPERA_MAXIMA_MS
        ? ESPERA_PASARELA_MS
        : false,
  })

  if (pedido.isPending) return <Cargando texto="Cargando tu pedido…" />
  if (pedido.isError && !correoEscrito) {
    return <AvisoError error={pedido.error} reintentar={() => void pedido.refetch()} />
  }
  if (!pedido.data) {
    return (
      <div className={t.pagina}>
        <h1 className={t.tituloPagina}>Pedido {codigo}</h1>
        <p>Para verlo, escribe el correo con que hiciste el pedido.</p>
        {pedido.isError && <AvisoError error={pedido.error} />}
        <ConsultaPedido
          codigoInicial={codigo}
          soloCorreo
          alEncontrar={(_, correo) => setCorreoEscrito(correo)}
        />
      </div>
    )
  }
  return (
    <Detalle
      pedido={pedido.data}
      esperandoPasarela={esperandoPasarela}
      actualizar={() => void pedido.refetch()}
      actualizando={pedido.isFetching}
    />
  )
}

function Detalle({
  pedido,
  esperandoPasarela,
  actualizar,
  actualizando,
}: {
  pedido: Venta
  esperandoPasarela: boolean
  actualizar: () => void
  actualizando: boolean
}) {
  const { usuario } = useSesion()
  const pagado = estaPagado(pedido)

  // El pedido que salió del carrito ya se pagó: se vacía el carrito.
  useEffect(() => {
    if (pagado && pedidoActual()?.toUpperCase() === pedido.codigo.toUpperCase()) {
      vaciarCarrito()
      olvidarPedidoActual()
    }
  }, [pagado, pedido.codigo])

  const pendiente = pedido.estado === 'PENDIENTE_PAGO'
  const cancelado = ['CANCELADA', 'VENCIDA', 'REQUIERE_REEMBOLSO'].includes(pedido.estado)
  const pasos = [
    {
      nombre: 'Pagado',
      hecho: pagado,
      texto: pedido.fecha_pago ? formatearFechaHora(pedido.fecha_pago) : 'Cuando recibamos tu pago',
    },
    {
      nombre: pedido.tipo_envio === 'ENVIO' ? 'Enviado' : 'Listo para recoger',
      hecho: ['ENVIADA', 'ENTREGADA'].includes(pedido.estado),
      texto:
        pedido.tipo_envio === 'ENVIO'
          ? 'Te avisamos cuando salga'
          : 'Te avisamos cuando esté listo',
    },
    {
      nombre: 'Entregado',
      hecho: pedido.estado === 'ENTREGADA',
      texto:
        pedido.tipo_envio === 'ENVIO'
          ? [pedido.direccion_envio, pedido.ciudad_envio].filter(Boolean).join(', ')
          : 'En la tienda',
    },
  ]

  return (
    <div className={t.pagina}>
      <div>
        <h1 className={t.tituloPagina}>{TITULOS[pedido.estado] ?? 'Tu pedido'}</h1>
        <p className="muted">
          Pedido N.º {pedido.codigo}
          {pagado ? `. Te enviamos el resumen a ${pedido.email_cliente}.` : '.'}
        </p>
      </div>

      {pendiente && pagoPendiente(pedido) && (
        <Aviso>
          {esperandoPasarela ? (
            <p>Si acabas de pagar, estamos esperando la confirmación de la pasarela…</p>
          ) : (
            <p>Si ya pagaste, la confirmación puede tardar unos minutos.</p>
          )}
          <Boton variante="secundario" cargando={actualizando} onClick={actualizar}>
            Actualizar
          </Boton>
        </Aviso>
      )}
      {pedido.estado === 'CANCELADA' && pedido.motivo_cancelacion && (
        <Aviso>Motivo: {pedido.motivo_cancelacion}</Aviso>
      )}

      <div className={estilos.distribucion}>
        <div className={estilos.columna}>
          <section className={t.tarjetaBlanca} aria-labelledby="titulo-estado">
            <div className={t.cabeceraSeccion}>
              <h2 id="titulo-estado" className={estilos.subtitulo}>
                Estado
              </h2>
              <EtiquetaEstado tipo="venta" estado={pedido.estado} />
            </div>
            {!cancelado && (
              <ol className={estilos.pasos}>
                {pasos.map((p) => (
                  <li
                    key={p.nombre}
                    className={`${estilos.paso} ${p.hecho ? estilos.pasoHecho : ''}`}
                  >
                    <span className={estilos.punto} aria-hidden="true" />
                    <div>
                      <strong>
                        {p.nombre}
                        <span className="solo-lectores">
                          {p.hecho ? ' (hecho)' : ' (pendiente)'}
                        </span>
                      </strong>
                      {p.texto && <span className="muted">{p.texto}</span>}
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </section>
          <section className={t.tarjetaBlanca} aria-labelledby="titulo-productos">
            <h2 id="titulo-productos" className={estilos.subtitulo}>
              Productos
            </h2>
            <ResumenPedido pedido={pedido} conDetalles />
          </section>
        </div>

        <aside className={estilos.acciones} aria-label="Acciones">
          {pendiente && (
            <Link
              to={`/compra/pago?${new URLSearchParams({ pedido: pedido.codigo }).toString()}`}
              className={`${t.enlaceBoton} ${t.enlacePrincipal}`}
            >
              Ir a pagar
            </Link>
          )}
          {!usuario && (
            <Link to="/crear-cuenta" className={t.enlaceBoton}>
              Crear cuenta para seguir mis pedidos
            </Link>
          )}
          <Link to="/catalogo" className={t.enlaceBoton}>
            Seguir comprando
          </Link>
        </aside>
      </div>
    </div>
  )
}
