import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import type { Pago } from '../../admin/finanzas'
import { api, datos } from '../../api/cliente'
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
import { Paginas } from './Ventas'

const POR_PAGINA = 50
type Accion = 'confirmar' | 'rechazar' | 'reembolsar'

const TEXTO: Record<Accion, { titulo: string; boton: string; explicacion: string }> = {
  confirmar: {
    titulo: 'Confirmar el pago',
    boton: 'Confirmar pago',
    explicacion:
      'Confirma solo si ya viste el dinero en la cuenta. Si completa el total, la venta queda pagada.',
  },
  rechazar: {
    titulo: 'Rechazar el pago',
    boton: 'Rechazar pago',
    explicacion: 'El pago no cuenta para la venta. Úsalo cuando el dinero nunca llegó.',
  },
  reembolsar: {
    titulo: 'Marcar como reembolsado',
    boton: 'Marcar reembolsado',
    explicacion:
      'Registra que el dinero ya se le devolvió al cliente. Un reembolso en efectivo sale del turno de caja abierto.',
  },
}

/** A11. Pagos de todas las ventas: confirmar transferencias, rechazar o marcar reembolsos. */
export function Pagos() {
  const consultas = useQueryClient()
  const [estado, setEstado] = useState('PENDIENTE')
  const [metodo, setMetodo] = useState('')
  const [desde, setDesde] = useState('')
  const [hasta, setHasta] = useState('')
  const [pagina, setPagina] = useState(1)
  const [accion, setAccion] = useState<{ pago: Pago; tipo: Accion } | null>(null)
  const query = {
    pagina,
    tamano: POR_PAGINA,
    ...(estado ? { estado } : {}),
    ...(metodo ? { metodo } : {}),
    ...(desde ? { desde } : {}),
    ...(hasta ? { hasta } : {}),
  }
  const pagos = useQuery({
    queryKey: ['admin', 'pagos', query],
    queryFn: () => datos(api.GET('/api/v1/pagos/', { params: { query: query as never } })),
  })
  const cambiar = (set: (v: string) => void) => (v: string) => {
    set(v)
    setPagina(1)
  }

  const columnas: Columna<Pago>[] = [
    { clave: 'id', titulo: 'Pago', celda: (p) => `N.º ${p.id}` },
    { clave: 'venta', titulo: 'Venta', celda: (p) => `N.º ${p.venta}` },
    {
      clave: 'fecha',
      titulo: 'Fecha',
      celda: (p) => formatearFechaHora(p.fecha_confirmacion ?? p.fecha_creacion),
    },
    { clave: 'metodo', titulo: 'Medio', celda: (p) => NOMBRE_METODO[p.metodo] ?? p.metodo },
    {
      clave: 'referencia',
      titulo: 'Referencia',
      celda: (p) => p.referencia || p.referencia_pasarela || '—',
    },
    { clave: 'monto', titulo: 'Monto', alinear: 'num', celda: (p) => formatearPesos(p.monto) },
    {
      clave: 'estado',
      titulo: 'Estado',
      celda: (p) => <EtiquetaEstado tipo="pago" estado={p.estado} />,
    },
    {
      clave: 'acciones',
      titulo: 'Acciones',
      celda: (p) => (
        <div className={estilos.acciones}>
          {p.estado === 'PENDIENTE' && (
            <>
              <Boton
                variante="secundario"
                aria-label={`Confirmar el pago N.º ${p.id}`}
                onClick={() => setAccion({ pago: p, tipo: 'confirmar' })}
              >
                Confirmar
              </Boton>
              <Boton
                variante="secundario"
                aria-label={`Rechazar el pago N.º ${p.id}`}
                onClick={() => setAccion({ pago: p, tipo: 'rechazar' })}
              >
                Rechazar
              </Boton>
            </>
          )}
          {p.estado === 'CONFIRMADO' && !['SALDO_A_FAVOR', 'CAMBIO'].includes(p.metodo) && (
            <Boton
              variante="secundario"
              aria-label={`Reembolsar el pago N.º ${p.id}`}
              onClick={() => setAccion({ pago: p, tipo: 'reembolsar' })}
            >
              Reembolsar
            </Boton>
          )}
        </div>
      ),
    },
  ]

  return (
    <div className={estilos.pagina}>
      <h1 className={estilos.titulo}>Pagos</h1>
      <div className={estilos.filtros}>
        <Selector
          etiqueta="Estado"
          vacia="Todos"
          value={estado}
          onChange={(e) => cambiar(setEstado)(e.target.value)}
          opciones={Object.entries(ESTADOS.pago).map(([valor, d]) => ({ valor, texto: d.texto }))}
        />
        <Selector
          etiqueta="Medio"
          vacia="Todos"
          value={metodo}
          onChange={(e) => cambiar(setMetodo)(e.target.value)}
          opciones={Object.entries(NOMBRE_METODO).map(([valor, texto]) => ({ valor, texto }))}
        />
        <Campo
          etiqueta="Desde"
          type="date"
          value={desde}
          onChange={(e) => cambiar(setDesde)(e.target.value)}
        />
        <Campo
          etiqueta="Hasta"
          type="date"
          value={hasta}
          onChange={(e) => cambiar(setHasta)(e.target.value)}
        />
      </div>
      <AvisoError error={pagos.error} />
      {pagos.isPending ? (
        <Cargando />
      ) : (
        <>
          <Tabla
            titulo="Pagos"
            columnas={columnas}
            filas={pagos.data?.results ?? []}
            claveFila={(p) => p.id}
            vacio="No hay pagos con estos filtros."
          />
          <Paginas
            pagina={pagina}
            total={pagos.data?.count ?? 0}
            porPagina={POR_PAGINA}
            alCambiar={setPagina}
          />
        </>
      )}
      <DialogoConfirmacion
        abierto={accion !== null}
        titulo={accion ? `${TEXTO[accion.tipo].titulo} N.º ${accion.pago.id}` : ''}
        textoConfirmar={accion ? TEXTO[accion.tipo].boton : 'Confirmar'}
        peligro={accion?.tipo !== 'confirmar'}
        alCancelar={() => setAccion(null)}
        alConfirmar={async () => {
          if (!accion) return
          const opciones = { params: { path: { id: accion.pago.id } } }
          if (accion.tipo === 'confirmar')
            await datos(api.POST('/api/v1/pagos/{id}/confirmar/', opciones))
          else if (accion.tipo === 'rechazar')
            await datos(api.POST('/api/v1/pagos/{id}/rechazar/', opciones))
          else await datos(api.POST('/api/v1/pagos/{id}/reembolsar/', opciones))
          setAccion(null)
          void consultas.invalidateQueries({ queryKey: ['admin'] })
        }}
      >
        {accion && (
          <p>
            {NOMBRE_METODO[accion.pago.metodo] ?? accion.pago.metodo} por{' '}
            {formatearPesos(accion.pago.monto)} de la venta N.º {accion.pago.venta}.{' '}
            {TEXTO[accion.tipo].explicacion}
          </p>
        )}
      </DialogoConfirmacion>
    </div>
  )
}
