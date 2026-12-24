import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { NOMBRE_ROL, type UsuarioAdmin } from '../../admin/finanzas'
import { api, datos } from '../../api/cliente'
import { ErrorApi } from '../../api/errores'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Cargando } from '../../componentes/Cargando'
import { Selector } from '../../componentes/Selector'
import { Tabla, type Columna } from '../../componentes/Tabla'
import estilos from '../../estilos/pantallas.module.css'
import { useSesion } from '../../sesion/contexto'
import { formatearFechaHora } from '../../utilidades/fechas'

type Rol = NonNullable<UsuarioAdmin['rol']>
const ROLES = Object.entries(NOMBRE_ROL).map(([valor, texto]) => ({ valor, texto }))

/** A18. Crear vendedores, cambiar roles y desactivar cuentas (no se borran). */
export function Usuarios() {
  const consultas = useQueryClient()
  const { usuario: yo } = useSesion()
  const [rol, setRol] = useState('')
  const [activos, setActivos] = useState('true')
  const [buscar, setBuscar] = useState('')
  const [creando, setCreando] = useState(false)
  const query = {
    tamano: 100,
    ...(rol ? { rol } : {}),
    ...(activos ? { is_active: activos === 'true' } : {}),
    ...(buscar.trim() ? { search: buscar.trim() } : {}),
  }
  const usuarios = useQuery({
    queryKey: ['admin', 'usuarios', query],
    queryFn: () => datos(api.GET('/api/v1/usuarios/', { params: { query: query as never } })),
  })
  const cambiar = useMutation({
    mutationFn: ({ id, cambios }: { id: number; cambios: { rol?: Rol; is_active?: boolean } }) =>
      datos(api.PATCH('/api/v1/usuarios/{id}/', { params: { path: { id } }, body: cambios })),
    onSuccess: () => void consultas.invalidateQueries({ queryKey: ['admin', 'usuarios'] }),
  })

  const columnas: Columna<UsuarioAdmin>[] = [
    {
      clave: 'usuario',
      titulo: 'Usuario',
      celda: (u) => (
        <>
          {u.username}
          <div className={estilos.detalle}>
            {[u.first_name, u.last_name].filter(Boolean).join(' ')}
            {u.email && ` · ${u.email}`}
          </div>
        </>
      ),
    },
    {
      clave: 'rol',
      titulo: 'Rol',
      celda: (u) => (
        <select
          aria-label={`Rol de ${u.username}`}
          value={u.rol}
          disabled={u.id === yo?.id || cambiar.isPending}
          onChange={(e) => cambiar.mutate({ id: u.id, cambios: { rol: e.target.value as Rol } })}
        >
          {ROLES.map((r) => (
            <option key={r.valor} value={r.valor}>
              {r.texto}
            </option>
          ))}
        </select>
      ),
    },
    {
      clave: 'ingreso',
      titulo: 'Último ingreso',
      celda: (u) => (u.last_login ? formatearFechaHora(u.last_login) : 'Nunca'),
    },
    {
      clave: 'clave',
      titulo: 'Contraseña',
      celda: (u) => (u.debe_cambiar_clave ? 'Temporal (debe cambiarla)' : 'Propia'),
    },
    {
      clave: 'estado',
      titulo: 'Estado',
      celda: (u) =>
        u.id === yo?.id ? (
          'Tu cuenta'
        ) : (
          <Boton
            variante={u.is_active === false ? 'secundario' : 'peligro'}
            aria-label={`${u.is_active === false ? 'Activar' : 'Desactivar'} a ${u.username}`}
            disabled={cambiar.isPending}
            onClick={() =>
              cambiar.mutate({ id: u.id, cambios: { is_active: u.is_active === false } })
            }
          >
            {u.is_active === false ? 'Activar' : 'Desactivar'}
          </Boton>
        ),
    },
  ]

  return (
    <div className={estilos.pagina}>
      <div className={estilos.encabezado}>
        <h1 className={estilos.titulo}>Usuarios</h1>
        <Boton onClick={() => setCreando(!creando)} aria-expanded={creando}>
          Nuevo usuario
        </Boton>
      </div>
      {creando && <NuevoUsuario alCrear={() => setCreando(false)} />}
      <div className={estilos.filtros}>
        <Campo
          etiqueta="Buscar"
          type="search"
          value={buscar}
          onChange={(e) => setBuscar(e.target.value)}
        />
        <Selector
          etiqueta="Rol"
          vacia="Todos"
          value={rol}
          onChange={(e) => setRol(e.target.value)}
          opciones={ROLES}
        />
        <Selector
          etiqueta="Estado"
          vacia="Todos"
          value={activos}
          onChange={(e) => setActivos(e.target.value)}
          opciones={[
            { valor: 'true', texto: 'Activos' },
            { valor: 'false', texto: 'Desactivados' },
          ]}
        />
      </div>
      <AvisoError error={cambiar.error} />
      <AvisoError error={usuarios.error} />
      {usuarios.isPending ? (
        <Cargando />
      ) : (
        <Tabla
          titulo="Usuarios"
          columnas={columnas}
          filas={usuarios.data?.results ?? []}
          claveFila={(u) => u.id}
          vacio="No hay usuarios con estos filtros."
        />
      )}
      <p className={estilos.ayuda}>
        Un usuario no se borra: se desactiva. Un vendedor con un turno de caja abierto no se puede
        desactivar hasta cerrarlo.
      </p>
    </div>
  )
}

function NuevoUsuario({ alCrear }: { alCrear: () => void }) {
  const consultas = useQueryClient()
  const [username, setUsername] = useState('')
  const [nombre, setNombre] = useState('')
  const [apellido, setApellido] = useState('')
  const [email, setEmail] = useState('')
  const [rol, setRol] = useState<Rol>('VENDEDOR')
  const [clave, setClave] = useState('')
  const [creado, setCreado] = useState<string | null>(null)
  const crear = useMutation({
    mutationFn: () =>
      datos(
        api.POST('/api/v1/usuarios/', {
          body: {
            username: username.trim(),
            first_name: nombre.trim(),
            last_name: apellido.trim(),
            email: email.trim(),
            rol,
            is_active: true,
            password: clave,
          },
        }),
      ),
    onSuccess: (u) => {
      void consultas.invalidateQueries({ queryKey: ['admin', 'usuarios'] })
      setCreado(u.username)
    },
  })
  const error = (campo: string) =>
    crear.error instanceof ErrorApi ? crear.error.errorDe(campo) : undefined

  if (creado) {
    return (
      <div className={estilos.tarjeta}>
        <Aviso tono="ok">
          Usuario {creado} creado. Entrégale la contraseña temporal en persona: al ingresar deberá
          cambiarla.
        </Aviso>
        <Boton variante="secundario" onClick={alCrear}>
          Listo
        </Boton>
      </div>
    )
  }

  function enviar(e: FormEvent) {
    e.preventDefault()
    crear.mutate()
  }

  return (
    <form
      className={`${estilos.tarjeta} ${estilos.formulario}`}
      onSubmit={enviar}
      noValidate
      aria-label="Nuevo usuario"
    >
      <div className={estilos.filtros}>
        <Campo
          etiqueta="Usuario"
          autoComplete="off"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          error={error('username')}
        />
        <Campo
          etiqueta="Correo"
          type="email"
          autoComplete="off"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={error('email')}
        />
        <Selector
          etiqueta="Rol"
          value={rol}
          onChange={(e) => setRol(e.target.value as Rol)}
          opciones={ROLES}
        />
      </div>
      <div className={estilos.filtros}>
        <Campo etiqueta="Nombre" value={nombre} onChange={(e) => setNombre(e.target.value)} />
        <Campo etiqueta="Apellido" value={apellido} onChange={(e) => setApellido(e.target.value)} />
        <Campo
          etiqueta="Contraseña temporal"
          type="password"
          autoComplete="new-password"
          ayuda="Al ingresar por primera vez deberá cambiarla."
          value={clave}
          onChange={(e) => setClave(e.target.value)}
          error={error('password')}
        />
      </div>
      <AvisoError error={crear.error} />
      <Boton type="submit" cargando={crear.isPending}>
        Crear usuario
      </Boton>
    </form>
  )
}
