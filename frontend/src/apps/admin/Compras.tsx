import { useMutation, useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'

import { hoyIso, useProveedores, type Compra } from '../../admin/api'
import { api, datos } from '../../api/cliente'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { EtiquetaEstado } from '../../componentes/EtiquetaEstado'
import { Selector } from '../../componentes/Selector'
import { Tabla, type Columna } from '../../componentes/Tabla'
import estilos from '../../estilos/pantallas.module.css'
import { formatearFecha } from '../../utilidades/fechas'
import { formatearPesos } from '../../utilidades/pesos'

/** A9. Compras a proveedores: en borrador, recibidas o anuladas. */
export function Compras() {
  const proveedores = useProveedores()
  const [estado, setEstado] = useState('')
  const [creando, setCreando] = useState(false)
  const compras = useQuery({
    queryKey: ['admin', 'compras', estado],
    queryFn: () =>
      datos(
        api.GET('/api/v1/compras/', {
          params: {
            query: { tamano: 50, ...(estado ? { estado: estado as Compra['estado'] } : {}) },
          },
        }),
      ),
    select: (p) => p.results,
  })
  const nombres = new Map((proveedores.data ?? []).map((p) => [p.id, p.nombre]))
  const columnas: Columna<Compra>[] = [
    {
      clave: 'id',
      titulo: 'Compra',
      celda: (c) => <Link to={`/admin/compras/${c.id}`}>N.º {c.id}</Link>,
    },
    {
      clave: 'proveedor',
      titulo: 'Proveedor',
      celda: (c) => nombres.get(c.proveedor) ?? `#${c.proveedor}`,
    },
    { clave: 'factura', titulo: 'Factura', celda: (c) => c.numero_factura || '—' },
    { clave: 'fecha', titulo: 'Fecha', celda: (c) => formatearFecha(c.fecha_compra) },
    {
      clave: 'unidades',
      titulo: 'Unidades',
      alinear: 'num',
      celda: (c) => c.detalles.reduce((s, d) => s + d.cantidad, 0),
    },
    { clave: 'total', titulo: 'Total', alinear: 'num', celda: (c) => formatearPesos(c.total) },
    {
      clave: 'estado',
      titulo: 'Estado',
      celda: (c) => <EtiquetaEstado tipo="compra" estado={c.estado} />,
    },
    {
      clave: 'pago',
      titulo: 'Pago',
      celda: (c) => (c.por_pagar ? 'Por pagar' : c.fecha_pago ? 'Pagada' : '—'),
    },
  ]
  return (
    <div className={estilos.pagina}>
      <div className={estilos.encabezado}>
        <h1 className={estilos.titulo}>Compras</h1>
        <Boton onClick={() => setCreando(!creando)} aria-expanded={creando}>
          Nueva compra
        </Boton>
      </div>
      {creando && <NuevaCompra />}
      <div className={estilos.filtros}>
        <Selector
          etiqueta="Estado"
          vacia="Todas"
          value={estado}
          onChange={(e) => setEstado(e.target.value)}
          opciones={[
            { valor: 'BORRADOR', texto: 'Borrador' },
            { valor: 'RECIBIDA', texto: 'Recibida' },
            { valor: 'ANULADA', texto: 'Anulada' },
          ]}
        />
      </div>
      <AvisoError error={compras.error} />
      {compras.isPending ? (
        <Cargando />
      ) : (
        <Tabla
          titulo="Compras"
          columnas={columnas}
          filas={compras.data ?? []}
          claveFila={(c) => c.id}
          vacio="Todavía no hay compras."
        />
      )}
    </div>
  )
}

function NuevaCompra() {
  const navegar = useNavigate()
  const proveedores = useProveedores()
  const [proveedor, setProveedor] = useState('')
  const [factura, setFactura] = useState('')
  const [fecha, setFecha] = useState(hoyIso())
  const [aviso, setAviso] = useState<string>()
  const crear = useMutation({
    mutationFn: () =>
      datos(
        api.POST('/api/v1/compras/', {
          body: {
            proveedor: Number(proveedor),
            numero_factura: factura.trim(),
            fecha_compra: fecha,
            detalles: [],
          },
        }),
      ),
    onSuccess: (compra) => void navegar(`/admin/compras/${compra.id}/recibir`),
  })
  function enviar(e: FormEvent) {
    e.preventDefault()
    if (!proveedor) return setAviso('Elige el proveedor.')
    setAviso(undefined)
    crear.mutate()
  }
  return (
    <form
      className={`${estilos.tarjeta} ${estilos.formulario}`}
      onSubmit={enviar}
      noValidate
      aria-label="Nueva compra"
    >
      <div className={estilos.filtros}>
        <Selector
          etiqueta="Proveedor"
          vacia="Elige"
          value={proveedor}
          onChange={(e) => setProveedor(e.target.value)}
          opciones={(proveedores.data ?? [])
            .filter((p) => p.activo !== false)
            .map((p) => ({ valor: String(p.id), texto: p.nombre }))}
          error={aviso}
        />
        <Campo
          etiqueta="N.º de factura"
          value={factura}
          onChange={(e) => setFactura(e.target.value)}
        />
        <Campo
          etiqueta="Fecha"
          type="date"
          value={fecha}
          onChange={(e) => setFecha(e.target.value)}
        />
      </div>
      <p className={estilos.ayuda}>
        Se crea en borrador y se abre para escanear las prendas. ¿No está el proveedor?{' '}
        <Link to="/admin/proveedores">Créalo aquí</Link>.
      </p>
      <AvisoError error={crear.error} />
      <div className={estilos.acciones}>
        <Boton type="submit" cargando={crear.isPending}>
          Crear y escanear
        </Boton>
      </div>
    </form>
  )
}
