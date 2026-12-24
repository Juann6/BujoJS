import { zodResolver } from '@hookform/resolvers/zod'
import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { LogOut } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link } from 'react-router'
import { z } from 'zod'

import { api, datos } from '../../../api/cliente'
import type { components } from '../../../api/esquema'
import { Aviso } from '../../../componentes/Aviso'
import { AvisoError } from '../../../componentes/AvisoError'
import { Boton } from '../../../componentes/Boton'
import { Campo } from '../../../componentes/Campo'
import { Cargando } from '../../../componentes/Cargando'
import { EtiquetaEstado } from '../../../componentes/EtiquetaEstado'
import { Tabla, type Columna } from '../../../componentes/Tabla'
import { useSesion } from '../../../sesion/contexto'
import { NOMBRE_ROL, type Usuario } from '../../../sesion/roles'
import { useSalir } from '../../../sesion/useSalir'
import { formatearFecha } from '../../../utilidades/fechas'
import { erroresDeApi } from '../../../utilidades/formularios'
import { formatearPesos } from '../../../utilidades/pesos'
import estilos from './Cuenta.module.css'

type Venta = components['schemas']['Venta']

const POR_PAGINA = 10

/** T9: mis datos, contraseña y lista de mis pedidos. */
export function MiCuenta() {
  const { usuario } = useSesion()
  const salirA = useSalir()
  if (!usuario) return null // RequiereSesion garantiza el usuario

  return (
    <div className={estilos.cuenta}>
      <div className={estilos.cabecera}>
        <div>
          <h1>Mi cuenta</h1>
          <p className="muted">
            {usuario.username} · {NOMBRE_ROL[usuario.rol]}
          </p>
        </div>
        <div className={estilos.acciones}>
          {usuario.rol === 'ADMINISTRADOR' && <Link to="/admin">Ir a la administración</Link>}
          {usuario.rol !== 'CLIENTE' && <Link to="/caja">Ir a la caja</Link>}
          <Boton
            variante="secundario"
            icono={<LogOut size={18} aria-hidden="true" />}
            onClick={() => void salirA('/')}
          >
            Salir
          </Boton>
        </div>
      </div>
      <MisDatos usuario={usuario} />
      <section className={estilos.seccion} aria-labelledby="titulo-clave">
        <h2 id="titulo-clave">Contraseña</h2>
        <p className="muted">Cámbiala cuando quieras; necesitas la actual.</p>
        <Link to="/cambiar-clave">Cambiar contraseña</Link>
      </section>
      <MisPedidos />
    </div>
  )
}

const esquemaDatos = z.object({
  nombre: z.string().trim().max(150),
  apellido: z.string().trim().max(150),
  correo: z.union([z.literal(''), z.email('Escribe un correo válido.')]),
})
type DatosPersonales = z.infer<typeof esquemaDatos>

function MisDatos({ usuario }: { usuario: Usuario }) {
  const { actualizarUsuario } = useSesion()
  const formulario = useForm<DatosPersonales>({
    resolver: zodResolver(esquemaDatos),
    defaultValues: {
      nombre: usuario.first_name ?? '',
      apellido: usuario.last_name ?? '',
      correo: typeof usuario.email === 'string' ? usuario.email : '',
    },
  })
  const { errors, isDirty } = formulario.formState
  const guardado = useMutation({
    mutationFn: (d: DatosPersonales) =>
      datos(
        api.PATCH('/api/v1/auth/yo/', {
          body: { first_name: d.nombre, last_name: d.apellido, email: d.correo },
        }),
      ),
    onSuccess: (actualizado) => {
      actualizarUsuario(actualizado)
      formulario.reset({
        nombre: actualizado.first_name ?? '',
        apellido: actualizado.last_name ?? '',
        correo: typeof actualizado.email === 'string' ? actualizado.email : '',
      })
    },
    onError: (error) =>
      erroresDeApi(error, formulario.setError, {
        first_name: 'nombre',
        last_name: 'apellido',
        email: 'correo',
      }),
  })

  return (
    <section className={estilos.seccion} aria-labelledby="titulo-datos">
      <h2 id="titulo-datos">Mis datos</h2>
      {guardado.isSuccess && !isDirty && <Aviso tono="ok">Guardamos tus datos.</Aviso>}
      <AvisoError error={guardado.error} />
      <form
        className={estilos.formulario}
        onSubmit={formulario.handleSubmit((d) => guardado.mutate(d))}
        noValidate
      >
        <div className={estilos.fila}>
          <Campo
            etiqueta="Nombre"
            autoComplete="given-name"
            error={errors.nombre?.message}
            {...formulario.register('nombre')}
          />
          <Campo
            etiqueta="Apellido"
            autoComplete="family-name"
            error={errors.apellido?.message}
            {...formulario.register('apellido')}
          />
        </div>
        <Campo
          etiqueta="Correo"
          type="email"
          autoComplete="email"
          ayuda="Lo usamos para tus pedidos y para recuperar la contraseña."
          error={errors.correo?.message}
          {...formulario.register('correo')}
        />
        <div className={estilos.acciones}>
          <Boton type="submit" cargando={guardado.isPending} disabled={!isDirty}>
            Guardar cambios
          </Boton>
        </div>
      </form>
    </section>
  )
}

const COLUMNAS: Columna<Venta>[] = [
  {
    clave: 'codigo',
    titulo: 'Pedido',
    celda: (v) => <Link to={`/pedido/${encodeURIComponent(v.codigo)}`}>{v.codigo}</Link>,
  },
  { clave: 'fecha', titulo: 'Fecha', celda: (v) => formatearFecha(v.fecha_venta) },
  {
    clave: 'estado',
    titulo: 'Estado',
    celda: (v) => <EtiquetaEstado tipo="venta" estado={v.estado} />,
  },
  { clave: 'total', titulo: 'Total', alinear: 'num', celda: (v) => formatearPesos(v.total_venta) },
]

function MisPedidos() {
  const [pagina, setPagina] = useState(1)
  const pedidos = useQuery({
    queryKey: ['pedidos', 'mios', pagina],
    queryFn: () =>
      datos(api.GET('/api/v1/pedidos/', { params: { query: { pagina, tamano: POR_PAGINA } } })),
    placeholderData: keepPreviousData,
  })
  const total = pedidos.data?.count ?? 0
  const paginas = Math.max(1, Math.ceil(total / POR_PAGINA))

  return (
    <section className={estilos.seccion} aria-labelledby="titulo-pedidos">
      <h2 id="titulo-pedidos">Mis pedidos</h2>
      {pedidos.isPending ? (
        <Cargando texto="Cargando tus pedidos…" />
      ) : pedidos.isError ? (
        <AvisoError error={pedidos.error} reintentar={() => void pedidos.refetch()} />
      ) : (
        <>
          <Tabla
            titulo="Mis pedidos"
            columnas={COLUMNAS}
            filas={pedidos.data.results}
            claveFila={(v) => v.id}
            vacio="Todavía no tienes pedidos."
          />
          {paginas > 1 && (
            <nav className={estilos.paginas} aria-label="Páginas de pedidos">
              <Boton
                variante="secundario"
                disabled={pagina <= 1 || pedidos.isFetching}
                onClick={() => setPagina((p) => p - 1)}
              >
                Anteriores
              </Boton>
              <span className="muted">
                Página {pagina} de {paginas}
              </span>
              <Boton
                variante="secundario"
                disabled={pagina >= paginas || pedidos.isFetching}
                onClick={() => setPagina((p) => p + 1)}
              >
                Siguientes
              </Boton>
            </nav>
          )}
        </>
      )}
    </section>
  )
}
