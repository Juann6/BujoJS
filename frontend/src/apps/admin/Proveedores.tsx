import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { claveLista, useProveedores, type Proveedor } from '../../admin/api'
import { api, datos } from '../../api/cliente'
import { ErrorApi } from '../../api/errores'
import { AreaTexto } from '../../componentes/AreaTexto'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { Casilla } from '../../componentes/Casilla'
import { Tabla, type Columna } from '../../componentes/Tabla'
import estilos from '../../estilos/pantallas.module.css'

/** A8. Datos de cada proveedor. */
export function Proveedores() {
  const proveedores = useProveedores()
  const [editando, setEditando] = useState<Proveedor | 'nuevo' | null>(null)
  const columnas: Columna<Proveedor>[] = [
    { clave: 'nombre', titulo: 'Nombre', celda: (p) => p.nombre },
    { clave: 'nit', titulo: 'NIT', celda: (p) => p.nit || '—' },
    {
      clave: 'contacto',
      titulo: 'Contacto',
      celda: (p) => [p.contacto, p.telefono].filter(Boolean).join(' · ') || '—',
    },
    { clave: 'email', titulo: 'Correo', celda: (p) => p.email || '—' },
    {
      clave: 'activo',
      titulo: 'Estado',
      celda: (p) => (p.activo === false ? 'Inactivo' : 'Activo'),
    },
    {
      clave: 'accion',
      titulo: 'Acción',
      celda: (p) => (
        <Boton
          variante="secundario"
          aria-label={`Editar ${p.nombre}`}
          onClick={() => setEditando(p)}
        >
          Editar
        </Boton>
      ),
    },
  ]
  return (
    <div className={estilos.pagina}>
      <div className={estilos.encabezado}>
        <h1 className={estilos.titulo}>Proveedores</h1>
        <Boton onClick={() => setEditando('nuevo')}>Nuevo proveedor</Boton>
      </div>
      {editando && (
        <FormularioProveedor
          key={editando === 'nuevo' ? 'nuevo' : editando.id}
          inicial={editando === 'nuevo' ? null : editando}
          alTerminar={() => setEditando(null)}
        />
      )}
      <AvisoError error={proveedores.error} />
      {proveedores.isPending ? (
        <Cargando />
      ) : (
        <Tabla
          titulo="Proveedores"
          columnas={columnas}
          filas={proveedores.data ?? []}
          claveFila={(p) => p.id}
          vacio="Todavía no hay proveedores."
        />
      )}
    </div>
  )
}

function FormularioProveedor({
  inicial,
  alTerminar,
}: {
  inicial: Proveedor | null
  alTerminar: () => void
}) {
  const consultas = useQueryClient()
  const [d, setD] = useState({
    nombre: inicial?.nombre ?? '',
    nit: inicial?.nit ?? '',
    contacto: inicial?.contacto ?? '',
    telefono: inicial?.telefono ?? '',
    email: inicial?.email ?? '',
    direccion: inicial?.direccion ?? '',
    notas: inicial?.notas ?? '',
    activo: inicial?.activo ?? true,
  })
  const guardar = useMutation({
    mutationFn: () => {
      const cuerpo = { ...d, nombre: d.nombre.trim(), nit: d.nit.trim() || null }
      return inicial
        ? datos(
            api.PATCH('/api/v1/proveedores/{id}/', {
              params: { path: { id: inicial.id } },
              body: cuerpo,
            }),
          )
        : datos(api.POST('/api/v1/proveedores/', { body: cuerpo }))
    },
    onSuccess: () => {
      void consultas.invalidateQueries({ queryKey: claveLista('proveedores') })
      alTerminar()
    },
  })
  const error = (c: string) =>
    guardar.error instanceof ErrorApi ? guardar.error.errorDe(c) : undefined
  const campo = (clave: keyof typeof d, etiqueta: string) => (
    <Campo
      etiqueta={etiqueta}
      value={String(d[clave])}
      onChange={(e) => setD({ ...d, [clave]: e.target.value })}
      error={error(clave)}
    />
  )
  function enviar(e: FormEvent) {
    e.preventDefault()
    guardar.mutate()
  }
  return (
    <form
      className={`${estilos.tarjeta} ${estilos.formulario}`}
      onSubmit={enviar}
      noValidate
      aria-label={inicial ? `Editar ${inicial.nombre}` : 'Nuevo proveedor'}
    >
      <h2 className={estilos.subtitulo}>
        {inicial ? `Editar ${inicial.nombre}` : 'Nuevo proveedor'}
      </h2>
      <div className={estilos.filtros}>
        {campo('nombre', 'Nombre')}
        {campo('nit', 'NIT')}
        {campo('contacto', 'Persona de contacto')}
        {campo('telefono', 'Teléfono')}
        {campo('email', 'Correo')}
        {campo('direccion', 'Dirección')}
      </div>
      <AreaTexto
        etiqueta="Notas"
        value={d.notas}
        onChange={(e) => setD({ ...d, notas: e.target.value })}
      />
      <Casilla
        etiqueta="Activo"
        checked={d.activo}
        onChange={(e) => setD({ ...d, activo: e.target.checked })}
      />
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
