import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { claveLista, useDescuentos, type Descuento } from '../../admin/api'
import { api, datos } from '../../api/cliente'
import { ErrorApi } from '../../api/errores'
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

/** "2026-12-24T10:00:00-05:00" → "2026-12-24T10:00" (hora local, para datetime-local). */
function aLocal(iso: string | null | undefined): string {
  if (!iso) return ''
  const f = new Date(iso)
  if (Number.isNaN(f.getTime())) return ''
  const dos = (n: number) => String(n).padStart(2, '0')
  return `${f.getFullYear()}-${dos(f.getMonth() + 1)}-${dos(f.getDate())}T${dos(f.getHours())}:${dos(f.getMinutes())}`
}

const valorDe = (d: Descuento) =>
  d.tipo === 'PORCENTAJE' ? `${Number(d.valor)} %` : formatearPesos(d.valor)

/** A5. Descuentos por porcentaje o valor fijo, con vigencia. Se asignan en el precio de cada variación. */
export function Descuentos() {
  const descuentos = useDescuentos()
  const [editando, setEditando] = useState<Descuento | 'nuevo' | null>(null)
  const columnas: Columna<Descuento>[] = [
    { clave: 'nombre', titulo: 'Nombre', celda: (d) => d.nombre },
    { clave: 'valor', titulo: 'Descuento', alinear: 'num', celda: valorDe },
    { clave: 'inicio', titulo: 'Desde', celda: (d) => formatearFechaHora(d.fecha_inicio) },
    {
      clave: 'fin',
      titulo: 'Hasta',
      celda: (d) => (d.fecha_fin ? formatearFechaHora(d.fecha_fin) : 'Sin fin'),
    },
    {
      clave: 'vigente',
      titulo: 'Estado',
      celda: (d) => (d.vigente ? 'Vigente' : d.activo ? 'Fuera de fecha' : 'Inactivo'),
    },
    {
      clave: 'accion',
      titulo: 'Acción',
      celda: (d) => (
        <Boton
          variante="secundario"
          aria-label={`Editar ${d.nombre}`}
          onClick={() => setEditando(d)}
        >
          Editar
        </Boton>
      ),
    },
  ]
  return (
    <div className={estilos.pagina}>
      <div className={estilos.encabezado}>
        <h1 className={estilos.titulo}>Descuentos</h1>
        <Boton onClick={() => setEditando('nuevo')}>Nuevo descuento</Boton>
      </div>
      <p className={estilos.ayuda}>
        Para aplicar un descuento, elígelo en el precio de cada variación.
      </p>
      {editando && (
        <FormularioDescuento
          key={editando === 'nuevo' ? 'nuevo' : editando.id}
          inicial={editando === 'nuevo' ? null : editando}
          alTerminar={() => setEditando(null)}
        />
      )}
      <AvisoError error={descuentos.error} />
      {descuentos.isPending ? (
        <Cargando />
      ) : (
        <Tabla
          titulo="Descuentos"
          columnas={columnas}
          filas={descuentos.data ?? []}
          claveFila={(d) => d.id}
          vacio="Todavía no hay descuentos."
        />
      )}
    </div>
  )
}

function FormularioDescuento({
  inicial,
  alTerminar,
}: {
  inicial: Descuento | null
  alTerminar: () => void
}) {
  const consultas = useQueryClient()
  const [nombre, setNombre] = useState(inicial?.nombre ?? '')
  const [tipo, setTipo] = useState<Descuento['tipo']>(inicial?.tipo ?? 'PORCENTAJE')
  const [valor, setValor] = useState(inicial ? String(Number(inicial.valor)) : '')
  const [inicio, setInicio] = useState(aLocal(inicial?.fecha_inicio))
  const [fin, setFin] = useState(aLocal(inicial?.fecha_fin))
  const [activo, setActivo] = useState(inicial?.activo ?? true)
  const guardar = useMutation({
    mutationFn: () => {
      const cuerpo = {
        nombre: nombre.trim(),
        tipo,
        valor: valor.replace(/\./g, '').replace(',', '.') || '0',
        activo,
        fecha_fin: fin ? new Date(fin).toISOString() : null,
        ...(inicio ? { fecha_inicio: new Date(inicio).toISOString() } : {}),
      }
      return inicial
        ? datos(
            api.PATCH('/api/v1/descuentos/{id}/', {
              params: { path: { id: inicial.id } },
              body: cuerpo,
            }),
          )
        : datos(api.POST('/api/v1/descuentos/', { body: cuerpo }))
    },
    onSuccess: () => {
      void consultas.invalidateQueries({ queryKey: claveLista('descuentos') })
      alTerminar()
    },
  })
  const error = (c: string) =>
    guardar.error instanceof ErrorApi ? guardar.error.errorDe(c) : undefined
  function enviar(e: FormEvent) {
    e.preventDefault()
    guardar.mutate()
  }
  return (
    <form
      className={`${estilos.tarjeta} ${estilos.formulario}`}
      onSubmit={enviar}
      noValidate
      aria-label={inicial ? `Editar ${inicial.nombre}` : 'Nuevo descuento'}
    >
      <h2 className={estilos.subtitulo}>
        {inicial ? `Editar ${inicial.nombre}` : 'Nuevo descuento'}
      </h2>
      <div className={estilos.filtros}>
        <Campo
          etiqueta="Nombre"
          value={nombre}
          onChange={(e) => setNombre(e.target.value)}
          error={error('nombre')}
        />
        <Selector
          etiqueta="Tipo"
          value={tipo}
          onChange={(e) => setTipo(e.target.value as Descuento['tipo'])}
          opciones={[
            { valor: 'PORCENTAJE', texto: 'Porcentaje' },
            { valor: 'FIJO', texto: 'Valor fijo (pesos)' },
          ]}
        />
        <Campo
          etiqueta={tipo === 'PORCENTAJE' ? 'Porcentaje' : 'Valor en pesos'}
          inputMode="decimal"
          value={valor}
          onChange={(e) => setValor(e.target.value)}
          error={error('valor')}
        />
        <Campo
          etiqueta="Desde"
          type="datetime-local"
          value={inicio}
          onChange={(e) => setInicio(e.target.value)}
          error={error('fecha_inicio')}
        />
        <Campo
          etiqueta="Hasta (opcional)"
          type="datetime-local"
          value={fin}
          onChange={(e) => setFin(e.target.value)}
          error={error('fecha_fin')}
        />
      </div>
      <Casilla etiqueta="Activo" checked={activo} onChange={(e) => setActivo(e.target.checked)} />
      <AvisoError error={guardar.error} />
      <div className={estilos.acciones}>
        <Boton type="submit" cargando={guardar.isPending}>
          Guardar
        </Boton>
        <Boton variante="secundario" onClick={alTerminar}>
          Cancelar
        </Boton>
      </div>
    </form>
  )
}
