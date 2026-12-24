import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { hoyIso, useProveedores } from '../../admin/api'
import {
  limitesMes,
  MEDIOS_PAGO,
  mesDe,
  nombreMes,
  type CategoriaGasto,
  type Gasto,
  type MedioPago,
} from '../../admin/finanzas'
import { enviarFormulario } from '../../api/archivos'
import { api, datos } from '../../api/cliente'
import { AvisoUsuario, ErrorApi } from '../../api/errores'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { Casilla } from '../../componentes/Casilla'
import { DialogoConfirmacion } from '../../componentes/DialogoConfirmacion'
import { Selector } from '../../componentes/Selector'
import { Tabla, type Columna } from '../../componentes/Tabla'
import estilos from '../../estilos/pantallas.module.css'
import { deCentavos, leerPesos } from '../../utilidades/dinero'
import { formatearFecha } from '../../utilidades/fechas'
import { formatearPesos } from '../../utilidades/pesos'

const CLAVE_CATEGORIAS = ['admin', 'categorias-gasto'] as const

function useCategoriasGasto() {
  return useQuery({
    queryKey: CLAVE_CATEGORIAS,
    queryFn: () =>
      datos(api.GET('/api/v1/categorias-gasto/', { params: { query: { tamano: 100 } } })),
    select: (p) => p.results,
  })
}

/** A14. Gastos del negocio por mes y categoría. No se borran: se anulan con un motivo. */
export function Gastos() {
  const consultas = useQueryClient()
  const [mes, setMes] = useState(mesDe())
  const [categoria, setCategoria] = useState('')
  const [verAnulados, setVerAnulados] = useState(false)
  const [creando, setCreando] = useState(false)
  const [anulando, setAnulando] = useState<Gasto | null>(null)
  const [motivo, setMotivo] = useState('')
  const categorias = useCategoriasGasto()
  const rango = /^\d{4}-\d{2}$/.test(mes) ? limitesMes(mes) : null
  const gastos = useQuery({
    queryKey: ['admin', 'gastos', rango, categoria, verAnulados],
    queryFn: () =>
      datos(
        api.GET('/api/v1/gastos/', {
          params: {
            query: {
              ...rango,
              tamano: 100,
              ...(categoria ? { categoria: Number(categoria) } : {}),
              ...(verAnulados ? {} : { anulado: false }),
            },
          },
        }),
      ),
    enabled: rango !== null,
  })
  const lista = gastos.data?.results ?? []
  const total = lista.filter((g) => !g.anulado).reduce((s, g) => s + (leerPesos(g.valor) ?? 0), 0)

  const columnas: Columna<Gasto>[] = [
    { clave: 'fecha', titulo: 'Fecha', celda: (g) => formatearFecha(g.fecha) },
    {
      clave: 'categoria',
      titulo: 'Categoría',
      celda: (g) => (g.es_nomina ? `${g.categoria_nombre} (nómina)` : g.categoria_nombre),
    },
    {
      clave: 'descripcion',
      titulo: 'Descripción',
      celda: (g) => (
        <>
          {g.descripcion}
          {g.proveedor_nombre && <div className={estilos.detalle}>{g.proveedor_nombre}</div>}
          {g.anulado && <div className={estilos.detalle}>Anulado: {g.motivo_anulacion}</div>}
        </>
      ),
    },
    {
      clave: 'medio',
      titulo: 'Medio de pago',
      celda: (g) => MEDIOS_PAGO.find((m) => m.valor === g.medio_pago)?.texto ?? g.medio_pago,
    },
    {
      clave: 'valor',
      titulo: 'Valor',
      alinear: 'num',
      celda: (g) => (g.anulado ? <s>{formatearPesos(g.valor)}</s> : formatearPesos(g.valor)),
    },
    {
      clave: 'comprobante',
      titulo: 'Comprobante',
      celda: (g) =>
        g.comprobante ? (
          <a href={g.comprobante} target="_blank" rel="noreferrer">
            Ver
          </a>
        ) : (
          '—'
        ),
    },
    {
      clave: 'acciones',
      titulo: 'Acciones',
      celda: (g) =>
        g.anulado ? (
          'Anulado'
        ) : (
          <Boton
            variante="secundario"
            aria-label={`Anular ${g.descripcion}`}
            onClick={() => {
              setMotivo('')
              setAnulando(g)
            }}
          >
            Anular
          </Boton>
        ),
    },
  ]

  return (
    <div className={estilos.pagina}>
      <div className={estilos.encabezado}>
        <h1 className={estilos.titulo}>Gastos</h1>
        <Boton onClick={() => setCreando(!creando)} aria-expanded={creando}>
          Registrar gasto
        </Boton>
      </div>
      {creando && (
        <NuevoGasto categorias={categorias.data ?? []} alGuardar={() => setCreando(false)} />
      )}
      <div className={estilos.filtros}>
        <Campo etiqueta="Mes" type="month" value={mes} onChange={(e) => setMes(e.target.value)} />
        <Selector
          etiqueta="Categoría"
          vacia="Todas"
          value={categoria}
          onChange={(e) => setCategoria(e.target.value)}
          opciones={(categorias.data ?? []).map((c) => ({
            valor: String(c.id),
            texto: c.es_nomina ? `${c.nombre} (nómina)` : c.nombre,
          }))}
        />
        <Casilla
          etiqueta="Ver anulados"
          checked={verAnulados}
          onChange={(e) => setVerAnulados(e.target.checked)}
        />
      </div>
      <AvisoError error={gastos.error} />
      {gastos.isPending ? (
        <Cargando />
      ) : (
        <>
          <p>
            <strong>
              Total de {nombreMes(mes)}: {formatearPesos(deCentavos(total))}
            </strong>{' '}
            · {lista.filter((g) => !g.anulado).length} gastos
          </p>
          <Tabla
            titulo="Gastos"
            columnas={columnas}
            filas={lista}
            claveFila={(g) => g.id}
            vacio="No hay gastos en este mes."
          />
        </>
      )}
      <CategoriasGasto categorias={categorias.data ?? []} />
      <DialogoConfirmacion
        abierto={anulando !== null}
        titulo="¿Anular este gasto?"
        textoConfirmar="Anular gasto"
        peligro
        alCancelar={() => setAnulando(null)}
        alConfirmar={async () => {
          if (!anulando) return
          if (!motivo.trim()) throw new AvisoUsuario('Escribe el motivo.')
          await datos(
            api.POST('/api/v1/gastos/{id}/anular/', {
              params: { path: { id: anulando.id } },
              body: { motivo: motivo.trim() },
            }),
          )
          setAnulando(null)
          void consultas.invalidateQueries({ queryKey: ['admin', 'gastos'] })
        }}
      >
        <p>
          {anulando?.descripcion} · {formatearPesos(anulando?.valor)}. Deja de contar en el flujo de
          caja y en el estado de resultados.
        </p>
        <Campo etiqueta="Motivo" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
      </DialogoConfirmacion>
    </div>
  )
}

function NuevoGasto({
  categorias,
  alGuardar,
}: {
  categorias: CategoriaGasto[]
  alGuardar: () => void
}) {
  const consultas = useQueryClient()
  const proveedores = useProveedores()
  const [fecha, setFecha] = useState(hoyIso())
  const [categoria, setCategoria] = useState('')
  const [descripcion, setDescripcion] = useState('')
  const [valor, setValor] = useState('')
  const [medio, setMedio] = useState<MedioPago>('TRANSFERENCIA')
  const [proveedor, setProveedor] = useState('')
  const [archivo, setArchivo] = useState<File | null>(null)
  const [aviso, setAviso] = useState<string>()
  const guardar = useMutation({
    mutationFn: async () => {
      const cuerpo = {
        fecha,
        categoria: Number(categoria),
        descripcion: descripcion.trim(),
        valor: deCentavos(leerPesos(valor) ?? 0),
        medio_pago: medio,
        proveedor: proveedor ? Number(proveedor) : null,
      }
      if (!archivo) return datos(api.POST('/api/v1/gastos/', { body: cuerpo }))
      const formulario = new FormData()
      for (const [clave, v] of Object.entries(cuerpo))
        if (v !== null) formulario.append(clave, String(v))
      formulario.append('comprobante', archivo)
      return enviarFormulario<Gasto>('/gastos/', formulario)
    },
    onSuccess: () => {
      void consultas.invalidateQueries({ queryKey: ['admin', 'gastos'] })
      alGuardar()
    },
  })
  const error = (campo: string) =>
    guardar.error instanceof ErrorApi ? guardar.error.errorDe(campo) : undefined

  function enviar(e: FormEvent) {
    e.preventDefault()
    if (!categoria) return setAviso('Elige la categoría.')
    if (!descripcion.trim()) return setAviso('Escribe la descripción.')
    if (!leerPesos(valor)) return setAviso('Escribe el valor.')
    setAviso(undefined)
    guardar.mutate()
  }

  return (
    <form
      className={`${estilos.tarjeta} ${estilos.formulario}`}
      onSubmit={enviar}
      noValidate
      aria-label="Registrar gasto"
    >
      <div className={estilos.filtros}>
        <Campo
          etiqueta="Fecha"
          type="date"
          value={fecha}
          onChange={(e) => setFecha(e.target.value)}
          error={error('fecha')}
        />
        <Selector
          etiqueta="Categoría"
          vacia="Elige una"
          value={categoria}
          onChange={(e) => setCategoria(e.target.value)}
          opciones={categorias
            .filter((c) => c.activa !== false)
            .map((c) => ({
              valor: String(c.id),
              texto: c.es_nomina ? `${c.nombre} (nómina)` : c.nombre,
            }))}
        />
        <Campo
          etiqueta="Valor"
          inputMode="numeric"
          value={valor}
          onChange={(e) => setValor(e.target.value)}
          error={error('valor')}
        />
        <Selector
          etiqueta="Medio de pago"
          value={medio}
          onChange={(e) => setMedio(e.target.value as MedioPago)}
          opciones={MEDIOS_PAGO}
        />
      </div>
      <Campo
        etiqueta="Descripción"
        value={descripcion}
        onChange={(e) => setDescripcion(e.target.value)}
        error={error('descripcion')}
      />
      <div className={estilos.filtros}>
        <Selector
          etiqueta="Proveedor"
          vacia="Ninguno"
          value={proveedor}
          onChange={(e) => setProveedor(e.target.value)}
          opciones={(proveedores.data ?? []).map((p) => ({ valor: String(p.id), texto: p.nombre }))}
        />
        <Campo
          etiqueta="Comprobante (opcional)"
          type="file"
          accept="application/pdf,image/jpeg,image/png"
          ayuda="PDF, JPG o PNG de hasta 5 MB."
          onChange={(e) => setArchivo(e.target.files?.[0] ?? null)}
          error={error('comprobante')}
        />
      </div>
      {aviso && <AvisoError error={aviso} />}
      <AvisoError error={guardar.error} />
      <Boton type="submit" cargando={guardar.isPending}>
        Guardar gasto
      </Boton>
    </form>
  )
}

function CategoriasGasto({ categorias }: { categorias: CategoriaGasto[] }) {
  const consultas = useQueryClient()
  const [nombre, setNombre] = useState('')
  const [nomina, setNomina] = useState(false)
  const [guardado, setGuardado] = useState(false)
  const refrescar = () => void consultas.invalidateQueries({ queryKey: CLAVE_CATEGORIAS })
  const crear = useMutation({
    mutationFn: () =>
      datos(
        api.POST('/api/v1/categorias-gasto/', {
          body: { nombre: nombre.trim(), es_nomina: nomina, activa: true },
        }),
      ),
    onSuccess: () => {
      setNombre('')
      setNomina(false)
      setGuardado(true)
      refrescar()
    },
  })
  const alternar = useMutation({
    mutationFn: (c: CategoriaGasto) =>
      datos(
        api.PATCH('/api/v1/categorias-gasto/{id}/', {
          params: { path: { id: c.id } },
          body: { activa: c.activa === false },
        }),
      ),
    onSuccess: refrescar,
  })
  return (
    <section className={estilos.tarjeta} aria-label="Categorías de gasto">
      <h2 className={estilos.subtitulo}>Categorías de gasto</h2>
      <ul className={estilos.lineas}>
        {categorias.map((c) => (
          <li key={c.id} className={estilos.resultado}>
            <span>
              {c.nombre}
              {c.es_nomina && ' · nómina'}
              {c.activa === false && ' · inactiva'}
            </span>
            <Boton
              variante="secundario"
              aria-label={`${c.activa === false ? 'Activar' : 'Desactivar'} ${c.nombre}`}
              onClick={() => alternar.mutate(c)}
            >
              {c.activa === false ? 'Activar' : 'Desactivar'}
            </Boton>
          </li>
        ))}
      </ul>
      <AvisoError error={alternar.error} />
      <form
        className={estilos.enLinea}
        onSubmit={(e) => {
          e.preventDefault()
          setGuardado(false)
          if (nombre.trim()) crear.mutate()
        }}
      >
        <Campo
          etiqueta="Nueva categoría"
          value={nombre}
          onChange={(e) => setNombre(e.target.value)}
        />
        <Casilla
          etiqueta="Es nómina"
          checked={nomina}
          onChange={(e) => setNomina(e.target.checked)}
        />
        <Boton type="submit" variante="secundario" cargando={crear.isPending}>
          Agregar
        </Boton>
      </form>
      <AvisoError error={crear.error} />
      {guardado && <Aviso tono="ok">Categoría agregada.</Aviso>}
      <p className={estilos.ayuda}>
        Una categoría con gastos no se borra: se desactiva. Los gastos de nómina solo los ve el
        administrador.
      </p>
    </section>
  )
}
