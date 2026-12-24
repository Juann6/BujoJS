import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { api, datos } from '../../api/cliente'
import { detalleDe, type VentaCaja } from '../../caja/api'
import { CLAVE_PEDIDOS } from '../../caja/pedidos'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { EtiquetaEstado } from '../../componentes/EtiquetaEstado'
import { deCentavos, leerPesos } from '../../utilidades/dinero'
import { formatearFechaHora } from '../../utilidades/fechas'
import { formatearPesos } from '../../utilidades/pesos'
import estilos from '../../estilos/pantallas.module.css'

type Estado = 'PENDIENTE_PAGO' | 'PAGADA' | 'ENVIADA'

function usePedidos(estado: Estado) {
  return useQuery({
    queryKey: [...CLAVE_PEDIDOS, estado],
    queryFn: () =>
      datos(
        api.GET('/api/v1/ventas/', {
          params: { query: { canal: 'ONLINE', estado, tamano: 100 } },
        }),
      ),
    select: (pagina) => pagina.results,
    refetchInterval: 60_000,
  })
}

/**
 * C9. Pedidos de la tienda en línea: confirmar el costo del envío (el cliente paga después)
 * y despachar o entregar los pagados.
 */
export function Pedidos() {
  const pendientes = usePedidos('PENDIENTE_PAGO')
  const pagados = usePedidos('PAGADA')
  const enviados = usePedidos('ENVIADA')
  const porConfirmar = (pendientes.data ?? []).filter((p) => p.envio_por_confirmar)

  return (
    <div className={estilos.pagina}>
      <h1 className={estilos.titulo}>Pedidos por despachar</h1>
      <Seccion
        titulo="Envío por confirmar"
        consulta={pendientes}
        pedidos={porConfirmar}
        vacio="No hay pedidos esperando el costo del envío."
      />
      <Seccion
        titulo="Pagados: despachar o entregar"
        consulta={pagados}
        pedidos={pagados.data ?? []}
        vacio="No hay pedidos pagados por despachar."
      />
      <Seccion
        titulo="Enviados: confirmar la entrega"
        consulta={enviados}
        pedidos={enviados.data ?? []}
        vacio="No hay pedidos en camino."
      />
    </div>
  )
}

type PropsSeccion = {
  titulo: string
  consulta: { isPending: boolean; error: unknown; refetch: () => unknown }
  pedidos: VentaCaja[]
  vacio: string
}

function Seccion({ titulo, consulta, pedidos, vacio }: PropsSeccion) {
  return (
    <section className={estilos.formulario} aria-label={titulo}>
      <h2 className={estilos.subtitulo}>
        {titulo} {pedidos.length > 0 && `(${pedidos.length})`}
      </h2>
      {consulta.isPending ? (
        <Cargando />
      ) : consulta.error ? (
        <AvisoError error={consulta.error} reintentar={() => void consulta.refetch()} />
      ) : pedidos.length === 0 ? (
        <p className={estilos.ayuda}>{vacio}</p>
      ) : (
        pedidos.map((p) => <TarjetaPedido key={p.id} pedido={p} />)
      )}
    </section>
  )
}

type Accion = { tipo: 'envio'; costo: string } | { tipo: 'enviar' } | { tipo: 'entregar' }

function TarjetaPedido({ pedido: p }: { pedido: VentaCaja }) {
  const consultas = useQueryClient()
  const [costo, setCosto] = useState('')
  const [aviso, setAviso] = useState<string>()
  const accion = useMutation({
    mutationFn: (a: Accion) => {
      const params = { path: { id: p.id } }
      if (a.tipo === 'envio') {
        return datos(
          api.POST('/api/v1/ventas/{id}/envio/', { params, body: { costo_envio: a.costo } }),
        )
      }
      if (a.tipo === 'enviar') return datos(api.POST('/api/v1/ventas/{id}/enviar/', { params }))
      return datos(api.POST('/api/v1/ventas/{id}/entregar/', { params }))
    },
    onSuccess: () => consultas.invalidateQueries({ queryKey: CLAVE_PEDIDOS }),
  })

  function guardarCosto(evento: FormEvent) {
    evento.preventDefault()
    const centavos = leerPesos(costo)
    if (centavos === null) return setAviso('Escribe el costo (0 si el envío es gratis).')
    setAviso(undefined)
    accion.mutate({ tipo: 'envio', costo: deCentavos(centavos) })
  }

  const domicilio = p.tipo_envio === 'ENVIO'

  return (
    <article className={estilos.tarjeta} aria-label={`Pedido ${p.codigo}`}>
      <div className={estilos.encabezado}>
        <strong>Pedido {p.codigo}</strong>
        <EtiquetaEstado tipo="venta" estado={p.estado} />
      </div>
      <p className={estilos.detalle}>
        {formatearFechaHora(p.fecha_venta)} · {p.nombre_cliente}
        {p.telefono_cliente && ` · ${p.telefono_cliente}`}
      </p>
      <p>
        {domicilio
          ? `Envío a ${[p.direccion_envio, p.ciudad_envio].filter(Boolean).join(', ')}`
          : 'Recoge en la tienda'}
      </p>
      <ul className={estilos.detalle}>
        {p.detalles.map((d) => (
          <li key={d.id}>
            {d.cantidad} × {d.producto}{' '}
            {detalleDe(d.color, d.talla) && `(${detalleDe(d.color, d.talla)})`}
          </li>
        ))}
      </ul>
      <p>
        Total {formatearPesos(p.total_venta)}
        {p.envio_por_confirmar && ' sin el envío'}
      </p>
      {p.notas && <Aviso>{p.notas}</Aviso>}
      <AvisoError error={accion.error} />
      {p.envio_por_confirmar ? (
        <form className={estilos.enLinea} onSubmit={guardarCosto} noValidate>
          <Campo
            etiqueta="Costo del envío (sin IVA)"
            inputMode="numeric"
            autoComplete="off"
            value={costo}
            onChange={(e) => setCosto(e.target.value)}
            error={aviso}
            ayuda="Después de guardarlo, el cliente ya puede pagar el pedido."
          />
          <Boton type="submit" cargando={accion.isPending}>
            Guardar costo
          </Boton>
        </form>
      ) : p.estado === 'PAGADA' && domicilio ? (
        <div className={estilos.acciones}>
          <Boton cargando={accion.isPending} onClick={() => accion.mutate({ tipo: 'enviar' })}>
            Marcar como enviado
          </Boton>
        </div>
      ) : (
        <div className={estilos.acciones}>
          <Boton cargando={accion.isPending} onClick={() => accion.mutate({ tipo: 'entregar' })}>
            Marcar como entregado
          </Boton>
        </div>
      )}
    </article>
  )
}
