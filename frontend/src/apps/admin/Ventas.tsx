import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { NOMBRE_ORIGEN, type Venta } from '../../admin/finanzas'
import { api, datos } from '../../api/cliente'
import { AvisoUsuario } from '../../api/errores'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { DialogoConfirmacion } from '../../componentes/DialogoConfirmacion'
import { EtiquetaEstado } from '../../componentes/EtiquetaEstado'
import { ESTADOS } from '../../componentes/estados'
import { Selector } from '../../componentes/Selector'
import { Tabla, type Columna } from '../../componentes/Tabla'
import estilos from '../../estilos/pantallas.module.css'
import { NOMBRE_METODO } from '../../caja/api'
import { formatearFechaHora } from '../../utilidades/fechas'
import { formatearPesos } from '../../utilidades/pesos'

const POR_PAGINA = 50
const CANCELABLES = ['ABIERTA', 'PENDIENTE_PAGO', 'PAGADA']

/** A10. Ventas de todos los canales con filtros, detalle y cancelación con motivo. */
export function Ventas() {
  const consultas = useQueryClient()
  const [canal, setCanal] = useState('')
  const [origen, setOrigen] = useState('')
  const [estado, setEstado] = useState('')
  const [desde, setDesde] = useState('')
  const [hasta, setHasta] = useState('')
  const [buscar, setBuscar] = useState('')
  const [pagina, setPagina] = useState(1)
  const [abierta, setAbierta] = useState<Venta | null>(null)
  const [cancelando, setCancelando] = useState(false)
  const [motivo, setMotivo] = useState('')
  const query = {
    pagina,
    tamano: POR_PAGINA,
    ...(canal ? { canal } : {}),
    ...(origen ? { origen } : {}),
    ...(estado ? { estado } : {}),
    ...(desde ? { desde } : {}),
    ...(hasta ? { hasta } : {}),
    ...(buscar.trim() ? { search: buscar.trim() } : {}),
  }
  const ventas = useQuery({
    queryKey: ['admin', 'ventas', query],
    queryFn: () => datos(api.GET('/api/v1/ventas/', { params: { query: query as never } })),
  })
  const total = ventas.data?.count ?? 0
  const filtro =
    <T,>(set: (v: T) => void) =>
    (v: T) => {
      set(v)
      setPagina(1)
    }

  const columnas: Columna<Venta>[] = [
    {
      clave: 'venta',
      titulo: 'Venta',
      celda: (v) => (
        <Boton
          variante="secundario"
          aria-label={`Ver la venta ${v.codigo}`}
          aria-expanded={abierta?.id === v.id}
          onClick={() => setAbierta(abierta?.id === v.id ? null : v)}
        >
          N.º {v.id}
        </Boton>
      ),
    },
    {
      clave: 'fecha',
      titulo: 'Fecha',
      celda: (v) => formatearFechaHora(v.fecha_pago ?? v.fecha_venta),
    },
    {
      clave: 'cliente',
      titulo: 'Cliente',
      celda: (v) => (
        <>
          {v.nombre_cliente}
          <div className={estilos.detalle}>{v.codigo}</div>
        </>
      ),
    },
    {
      clave: 'canal',
      titulo: 'Canal',
      celda: (v) =>
        `${v.canal === 'ONLINE' ? 'En línea' : 'Tienda'} · ${NOMBRE_ORIGEN[v.origen ?? ''] ?? v.origen}`,
    },
    { clave: 'vendedor', titulo: 'Vendedor', celda: (v) => v.vendedor || '—' },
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
  ]

  return (
    <div className={estilos.pagina}>
      <h1 className={estilos.titulo}>Ventas y pedidos</h1>
      <div className={estilos.filtros}>
        <Campo
          etiqueta="Buscar"
          type="search"
          ayuda="Cliente, correo, teléfono o referencia de pago."
          value={buscar}
          onChange={(e) => filtro(setBuscar)(e.target.value)}
        />
        <Selector
          etiqueta="Canal"
          vacia="Todos"
          value={canal}
          onChange={(e) => filtro(setCanal)(e.target.value)}
          opciones={[
            { valor: 'TIENDA', texto: 'Tienda' },
            { valor: 'ONLINE', texto: 'En línea' },
          ]}
        />
        <Selector
          etiqueta="Origen"
          vacia="Todos"
          value={origen}
          onChange={(e) => filtro(setOrigen)(e.target.value)}
          opciones={Object.entries(NOMBRE_ORIGEN).map(([valor, texto]) => ({ valor, texto }))}
        />
        <Selector
          etiqueta="Estado"
          vacia="Todos"
          value={estado}
          onChange={(e) => filtro(setEstado)(e.target.value)}
          opciones={Object.entries(ESTADOS.venta).map(([valor, d]) => ({ valor, texto: d.texto }))}
        />
        <Campo
          etiqueta="Desde"
          type="date"
          value={desde}
          onChange={(e) => filtro(setDesde)(e.target.value)}
        />
        <Campo
          etiqueta="Hasta"
          type="date"
          value={hasta}
          onChange={(e) => filtro(setHasta)(e.target.value)}
        />
      </div>
      <AvisoError error={ventas.error} />
      {ventas.isPending ? (
        <Cargando />
      ) : (
        <>
          <Tabla
            titulo="Ventas"
            columnas={columnas}
            filas={ventas.data?.results ?? []}
            claveFila={(v) => v.id}
            vacio="No hay ventas con estos filtros."
          />
          <Paginas pagina={pagina} total={total} porPagina={POR_PAGINA} alCambiar={setPagina} />
        </>
      )}
      {abierta && (
        <DetalleVenta
          key={abierta.id}
          venta={abierta}
          alCancelar={() => {
            setMotivo('')
            setCancelando(true)
          }}
        />
      )}
      <DialogoConfirmacion
        abierto={cancelando}
        titulo={`¿Cancelar la venta N.º ${abierta?.id ?? ''}?`}
        textoConfirmar="Cancelar venta"
        textoCancelar="Volver"
        peligro
        alCancelar={() => setCancelando(false)}
        alConfirmar={async () => {
          if (!abierta) return
          if (!motivo.trim()) throw new AvisoUsuario('Escribe el motivo.')
          const venta = await datos(
            api.POST('/api/v1/ventas/{id}/cancelar/', {
              params: { path: { id: abierta.id } },
              body: { motivo: motivo.trim() },
            }),
          )
          setCancelando(false)
          setAbierta(venta)
          void consultas.invalidateQueries({ queryKey: ['admin', 'ventas'] })
        }}
      >
        <p>
          Las unidades vuelven al inventario. Si ya estaba pagada, queda como «requiere reembolso»
          para devolver el dinero desde Pagos.
        </p>
        <Campo etiqueta="Motivo" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
      </DialogoConfirmacion>
    </div>
  )
}

export function Paginas({
  pagina,
  total,
  porPagina,
  alCambiar,
}: {
  pagina: number
  total: number
  porPagina: number
  alCambiar: (pagina: number) => void
}) {
  const paginas = Math.max(1, Math.ceil(total / porPagina))
  if (paginas <= 1) return <p className={estilos.ayuda}>{total} en total</p>
  return (
    <nav className={estilos.acciones} aria-label="Páginas">
      <Boton variante="secundario" disabled={pagina <= 1} onClick={() => alCambiar(pagina - 1)}>
        Anterior
      </Boton>
      <span>
        Página {pagina} de {paginas} · {total} en total
      </span>
      <Boton
        variante="secundario"
        disabled={pagina >= paginas}
        onClick={() => alCambiar(pagina + 1)}
      >
        Siguiente
      </Boton>
    </nav>
  )
}

function DetalleVenta({ venta, alCancelar }: { venta: Venta; alCancelar: () => void }) {
  const detalle = useQuery({
    queryKey: ['admin', 'ventas', 'detalle', venta.id],
    queryFn: () => datos(api.GET('/api/v1/ventas/{id}/', { params: { path: { id: venta.id } } })),
    initialData: venta,
  })
  const v = detalle.data
  return (
    <section className={estilos.tarjeta} aria-label={`Detalle de la venta N.º ${v.id}`}>
      <div className={estilos.encabezado}>
        <h2 className={estilos.subtitulo}>
          Venta N.º {v.id} · {v.codigo}
        </h2>
        <EtiquetaEstado tipo="venta" estado={v.estado} />
      </div>
      <p>
        {v.nombre_cliente}
        {v.email_cliente && ` · ${v.email_cliente}`}
        {v.telefono_cliente && ` · ${v.telefono_cliente}`}
      </p>
      {v.tipo_envio === 'ENVIO' && (
        <p className={estilos.ayuda}>
          Envío a {v.direccion_envio}, {v.ciudad_envio}
          {v.envio_por_confirmar ? ' · costo por confirmar' : ` · ${formatearPesos(v.costo_envio)}`}
        </p>
      )}
      <ul className={estilos.lineas}>
        {v.detalles.map((d) => (
          <li key={d.id} className={estilos.resultado}>
            <div>
              <span className={estilos.nombre}>
                {d.cantidad} × {d.producto}
              </span>
              <span className={estilos.detalle}>
                {[d.color, d.talla].filter(Boolean).join(' · ')} · {d.sku}
                {Number(d.descuento_manual) > 0 &&
                  ` · descuento manual ${formatearPesos(d.descuento_manual)}${d.descuento_manual_motivo ? ` (${d.descuento_manual_motivo})` : ''}`}
              </span>
            </div>
            <span className="num">{formatearPesos(d.subtotal)}</span>
          </li>
        ))}
      </ul>
      <dl className={estilos.totales}>
        <dt>Subtotal sin IVA</dt>
        <dd>{formatearPesos(v.subtotal)}</dd>
        <dt>IVA</dt>
        <dd>{formatearPesos(v.total_iva)}</dd>
        <dt>Envío</dt>
        <dd>{formatearPesos(v.costo_envio)}</dd>
        <dt className={estilos.fuerte}>Total</dt>
        <dd className={estilos.fuerte}>{formatearPesos(v.total_venta)}</dd>
        <dt>Pagado</dt>
        <dd>{formatearPesos(v.total_pagado)}</dd>
      </dl>
      {v.pagos.length > 0 && (
        <>
          <h3 className={estilos.subtitulo}>Pagos</h3>
          <ul className={estilos.lineas}>
            {v.pagos.map((p) => (
              <li key={p.id} className={estilos.resultado}>
                <span>
                  {NOMBRE_METODO[p.metodo] ?? p.metodo} · {formatearPesos(p.monto)}
                  {p.referencia && ` · ${p.referencia}`}
                </span>
                <EtiquetaEstado tipo="pago" estado={p.estado} />
              </li>
            ))}
          </ul>
        </>
      )}
      {v.motivo_cancelacion && (
        <p>
          Cancelada el {formatearFechaHora(v.fecha_cancelacion)}: {v.motivo_cancelacion}
        </p>
      )}
      {v.notas && <p className={estilos.ayuda}>Notas: {v.notas}</p>}
      <AvisoError error={detalle.error} />
      {CANCELABLES.includes(v.estado) && (
        <Boton variante="peligro" onClick={alCancelar}>
          Cancelar venta
        </Boton>
      )}
    </section>
  )
}
