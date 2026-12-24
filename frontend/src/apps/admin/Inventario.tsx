import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'

import {
  CLAVE_ADMIN,
  nombreVariacion,
  porCodigo,
  useReporteInventario,
  useTodasLasVariaciones,
  type Movimiento,
  type VariacionAdmin,
} from '../../admin/api'
import { api, datos } from '../../api/cliente'
import { ErrorApi } from '../../api/errores'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { Casilla } from '../../componentes/Casilla'
import { Selector } from '../../componentes/Selector'
import { Tabla, type Columna } from '../../componentes/Tabla'
import estilos from '../../estilos/pantallas.module.css'
import { formatearFechaHora } from '../../utilidades/fechas'
import { formatearPesos } from '../../utilidades/pesos'
import { contiene } from '../../utilidades/texto'

const MAXIMO_FILAS = 100
const TIPOS: Record<string, string> = {
  ENTRADA: 'Entrada',
  VENTA: 'Venta',
  DEVOLUCION: 'Devolución',
  AJUSTE: 'Ajuste',
}

/** A7. Existencias, unidades apartadas, poco stock, historial y ajustes manuales. */
export function Inventario() {
  const reporte = useReporteInventario()
  const variaciones = useTodasLasVariaciones()
  const [pestana, setPestana] = useState<'existencias' | 'movimientos'>('existencias')
  const [elegida, setElegida] = useState<VariacionAdmin | null>(null)
  const todas = variaciones.data ?? []
  const apartadas = todas.reduce((s, v) => s + Math.max((v.stock ?? 0) - v.disponibles, 0), 0)

  return (
    <div className={estilos.pagina}>
      <div className={estilos.encabezado}>
        <h1 className={estilos.titulo}>Inventario</h1>
        <Link to="/admin/compras" className={estilos.enlaceBoton}>
          Registrar compra
        </Link>
      </div>
      <AvisoError error={reporte.error ?? variaciones.error} />
      <div className={estilos.indicadores}>
        <Dato
          titulo="Unidades en stock"
          valor={reporte.data && String(reporte.data.totales.unidades)}
        />
        <Dato
          titulo="Valor al costo"
          valor={reporte.data && formatearPesos(reporte.data.totales.valor_inventario)}
        />
        <Dato
          titulo="Apartadas por pedidos en línea"
          valor={variaciones.data && String(apartadas)}
        />
        <Dato
          titulo="Con poco stock"
          valor={reporte.data && String(reporte.data.poco_stock.length)}
        />
      </div>
      <div className={estilos.dosColumnas}>
        <section className={estilos.tarjeta} aria-label="Inventario">
          <div className={estilos.pestanas} role="tablist">
            <button
              type="button"
              role="tab"
              className={estilos.pestana}
              aria-selected={pestana === 'existencias'}
              onClick={() => setPestana('existencias')}
            >
              Existencias
            </button>
            <button
              type="button"
              role="tab"
              className={estilos.pestana}
              aria-selected={pestana === 'movimientos'}
              onClick={() => setPestana('movimientos')}
            >
              Movimientos
            </button>
          </div>
          {pestana === 'existencias' ? (
            variaciones.isPending ? (
              <Cargando />
            ) : (
              <Existencias
                variaciones={todas}
                umbral={reporte.data?.umbral ?? 5}
                alAjustar={setElegida}
              />
            )
          ) : (
            <Movimientos variaciones={todas} />
          )}
        </section>
        <Ajuste key={elegida?.id ?? 'ninguna'} variaciones={todas} inicial={elegida} />
      </div>
    </div>
  )
}

function Dato({ titulo, valor }: { titulo: string; valor?: string }) {
  return (
    <div className={estilos.indicador}>
      <span>{titulo}</span>
      <strong>{valor ?? '…'}</strong>
    </div>
  )
}

function Existencias({
  variaciones,
  umbral,
  alAjustar,
}: {
  variaciones: VariacionAdmin[]
  umbral: number
  alAjustar: (v: VariacionAdmin) => void
}) {
  const [buscar, setBuscar] = useState('')
  const [soloPoco, setSoloPoco] = useState(false)
  const filtradas = variaciones
    .filter((v) => !soloPoco || v.disponibles < umbral)
    .filter(
      (v) => !buscar || contiene(`${nombreVariacion(v)} ${v.sku} ${v.codigo_barras ?? ''}`, buscar),
    )
    .sort((a, b) => a.disponibles - b.disponibles)
  const columnas: Columna<VariacionAdmin>[] = [
    {
      clave: 'nombre',
      titulo: 'Variación',
      celda: (v) => <Link to={`/admin/variaciones/${v.id}`}>{nombreVariacion(v)}</Link>,
    },
    { clave: 'sku', titulo: 'SKU', celda: (v) => v.sku },
    { clave: 'stock', titulo: 'Stock', alinear: 'num', celda: (v) => v.stock ?? 0 },
    {
      clave: 'apartadas',
      titulo: 'Apartadas',
      alinear: 'num',
      celda: (v) => Math.max((v.stock ?? 0) - v.disponibles, 0),
    },
    { clave: 'disponibles', titulo: 'Disponibles', alinear: 'num', celda: (v) => v.disponibles },
    {
      clave: 'accion',
      titulo: 'Acción',
      celda: (v) => (
        <Boton
          variante="secundario"
          aria-label={`Ajustar ${nombreVariacion(v)}`}
          onClick={() => alAjustar(v)}
        >
          Ajustar
        </Boton>
      ),
    },
  ]
  return (
    <>
      <div className={estilos.filtros}>
        <Campo
          etiqueta="Buscar"
          type="search"
          value={buscar}
          onChange={(e) => setBuscar(e.target.value)}
        />
        <Casilla
          etiqueta={`Solo poco stock (menos de ${umbral})`}
          checked={soloPoco}
          onChange={(e) => setSoloPoco(e.target.checked)}
        />
      </div>
      <Tabla
        titulo="Existencias"
        columnas={columnas}
        filas={filtradas.slice(0, MAXIMO_FILAS)}
        claveFila={(v) => v.id}
        vacio="No hay variaciones con estos filtros."
      />
      {filtradas.length > MAXIMO_FILAS && (
        <p className={estilos.ayuda}>
          Mostrando {MAXIMO_FILAS} de {filtradas.length}. Busca para encontrar las demás.
        </p>
      )}
    </>
  )
}

function Movimientos({ variaciones }: { variaciones: VariacionAdmin[] }) {
  const [tipo, setTipo] = useState('')
  const movimientos = useQuery({
    queryKey: ['admin', 'movimientos', tipo],
    queryFn: () =>
      datos(
        api.GET('/api/v1/inventario/movimientos/', {
          params: { query: { tamano: 50, ...(tipo ? { tipo: tipo as Movimiento['tipo'] } : {}) } },
        }),
      ),
    select: (p) => p.results,
  })
  const nombres = new Map(variaciones.map((v) => [v.id, nombreVariacion(v)]))
  const referencia = (m: Movimiento) =>
    m.venta
      ? `Venta ${m.venta}`
      : m.compra
        ? `Compra ${m.compra}`
        : m.devolucion
          ? `Devolución ${m.devolucion}`
          : m.motivo
  const columnas: Columna<Movimiento>[] = [
    { clave: 'fecha', titulo: 'Fecha', celda: (m) => formatearFechaHora(m.fecha) },
    { clave: 'variacion', titulo: 'Variación', celda: (m) => nombres.get(m.variacion) ?? m.sku },
    { clave: 'tipo', titulo: 'Tipo', celda: (m) => TIPOS[m.tipo] ?? m.tipo },
    {
      clave: 'cantidad',
      titulo: 'Cantidad',
      alinear: 'num',
      celda: (m) => (m.cantidad > 0 ? `+${m.cantidad}` : m.cantidad),
    },
    {
      clave: 'stock',
      titulo: 'Stock',
      alinear: 'num',
      celda: (m) => `${m.stock_anterior} → ${m.stock_nuevo}`,
    },
    { clave: 'ref', titulo: 'Referencia', celda: referencia },
    { clave: 'usuario', titulo: 'Usuario', celda: (m) => m.usuario },
  ]
  return (
    <>
      <div className={estilos.filtros}>
        <Selector
          etiqueta="Tipo"
          vacia="Todos"
          value={tipo}
          onChange={(e) => setTipo(e.target.value)}
          opciones={Object.entries(TIPOS).map(([valor, texto]) => ({ valor, texto }))}
        />
      </div>
      <AvisoError error={movimientos.error} />
      {movimientos.isPending ? (
        <Cargando />
      ) : (
        <Tabla
          titulo="Últimos movimientos"
          columnas={columnas}
          filas={movimientos.data ?? []}
          claveFila={(m) => m.id}
          vacio="Sin movimientos."
        />
      )}
    </>
  )
}

function Ajuste({
  variaciones,
  inicial,
}: {
  variaciones: VariacionAdmin[]
  inicial: VariacionAdmin | null
}) {
  const consultas = useQueryClient()
  const [codigo, setCodigo] = useState(inicial?.sku ?? '')
  const [tipo, setTipo] = useState<'ENTRADA' | 'AJUSTE'>('AJUSTE')
  const [cantidad, setCantidad] = useState('')
  const [motivo, setMotivo] = useState('')
  const [aviso, setAviso] = useState<string>()
  const [listo, setListo] = useState<string>()
  const variacion = porCodigo(variaciones, codigo)
  const registrar = useMutation({
    mutationFn: (cuerpo: {
      variacion: number
      tipo: 'ENTRADA' | 'AJUSTE'
      cantidad: number
      motivo: string
    }) => datos(api.POST('/api/v1/inventario/movimientos/', { body: cuerpo })),
    onSuccess: (_r, cuerpo) => {
      void consultas.invalidateQueries({ queryKey: CLAVE_ADMIN })
      setListo(
        `${cuerpo.cantidad > 0 ? '+' : ''}${cuerpo.cantidad} registrado en ${variacion ? nombreVariacion(variacion) : ''}.`,
      )
      setCantidad('')
      setMotivo('')
    },
  })
  function enviar(e: FormEvent) {
    e.preventDefault()
    setListo(undefined)
    const n = Number(cantidad)
    if (!variacion) return setAviso('No encontramos una variación con ese SKU o código.')
    if (!Number.isInteger(n) || n === 0)
      return setAviso('Escribe una cantidad entera distinta de cero.')
    if (tipo === 'ENTRADA' && n < 0)
      return setAviso('Una entrada suma unidades: usa un número positivo.')
    if (!motivo.trim()) return setAviso('El motivo es obligatorio.')
    setAviso(undefined)
    registrar.mutate({ variacion: variacion.id, tipo, cantidad: n, motivo: motivo.trim() })
  }
  const error = (c: string) =>
    registrar.error instanceof ErrorApi ? registrar.error.errorDe(c) : undefined
  return (
    <form
      className={`${estilos.tarjeta} ${estilos.formulario}`}
      onSubmit={enviar}
      noValidate
      aria-label="Ajuste manual"
    >
      <h2 className={estilos.subtitulo}>Ajuste manual</h2>
      <Campo
        etiqueta="SKU o código de barras"
        value={codigo}
        onChange={(e) => setCodigo(e.target.value)}
        ayuda={
          variacion
            ? `${nombreVariacion(variacion)} · stock ${variacion.stock ?? 0}`
            : 'Usa «Ajustar» en la tabla o escribe el SKU.'
        }
        error={error('variacion')}
      />
      <Selector
        etiqueta="Tipo"
        value={tipo}
        onChange={(e) => setTipo(e.target.value as 'ENTRADA' | 'AJUSTE')}
        opciones={[
          { valor: 'AJUSTE', texto: 'Ajuste (suma o resta)' },
          { valor: 'ENTRADA', texto: 'Entrada' },
        ]}
      />
      <Campo
        etiqueta="Cantidad"
        inputMode="numeric"
        value={cantidad}
        onChange={(e) => setCantidad(e.target.value)}
        ayuda={
          tipo === 'AJUSTE'
            ? 'Negativa para restar (por ejemplo, −1 por una prenda dañada).'
            : undefined
        }
        error={error('cantidad')}
      />
      <Campo
        etiqueta="Motivo (obligatorio)"
        value={motivo}
        onChange={(e) => setMotivo(e.target.value)}
        error={error('motivo')}
      />
      {aviso && <AvisoError error={aviso} />}
      <AvisoError error={registrar.error} />
      {listo && <Aviso tono="ok">{listo}</Aviso>}
      <Boton type="submit" cargando={registrar.isPending}>
        Registrar ajuste
      </Boton>
      <p className={estilos.ayuda}>No se pueden quitar unidades apartadas por pedidos en línea.</p>
    </form>
  )
}
