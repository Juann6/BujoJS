import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { Link, Navigate, useSearchParams } from 'react-router'
import { z } from 'zod'

import { api, datos } from '../../../api/cliente'
import { AvisoError } from '../../../componentes/AvisoError'
import { Boton } from '../../../componentes/Boton'
import { Campo } from '../../../componentes/Campo'
import { useSesion } from '../../../sesion/contexto'
import { conVolver, destinoSeguro } from '../../../sesion/roles'
import { AYUDA_CLAVE, claveNueva, erroresDeApi } from '../../../utilidades/formularios'
import estilos from './Cuenta.module.css'

const esquema = z
  .object({
    nombre: z.string().trim().max(150),
    apellido: z.string().trim().max(150),
    usuario: z
      .string()
      .trim()
      .min(1, 'Escribe un nombre de usuario.')
      .max(150)
      .regex(/^[\w.@+-]+$/, 'Usa solo letras, números y . @ + - _ (sin espacios).'),
    correo: z.email('Escribe un correo válido.'),
    clave: claveNueva,
    confirmar: z.string(),
  })
  .refine((d) => d.clave === d.confirmar, {
    message: 'Las contraseñas no coinciden.',
    path: ['confirmar'],
  })
type Datos = z.infer<typeof esquema>

/** T8: crear una cuenta de cliente. Al crearla, ingresa de una vez. */
export function CrearCuenta() {
  const { usuario, ingresar } = useSesion()
  const [parametros] = useSearchParams()
  const volver = parametros.get('volver')
  const formulario = useForm<Datos>({
    resolver: zodResolver(esquema),
    defaultValues: { nombre: '', apellido: '', usuario: '', correo: '', clave: '', confirmar: '' },
  })
  const { errors } = formulario.formState
  const registro = useMutation({
    mutationFn: async (d: Datos) => {
      await datos(
        api.POST('/api/v1/auth/registro/', {
          body: {
            username: d.usuario,
            email: d.correo,
            password: d.clave,
            first_name: d.nombre,
            last_name: d.apellido,
          },
        }),
      )
      return ingresar(d.usuario, d.clave)
    },
    onError: (error) =>
      erroresDeApi(error, formulario.setError, {
        username: 'usuario',
        email: 'correo',
        password: 'clave',
        first_name: 'nombre',
        last_name: 'apellido',
      }),
  })

  if (usuario) return <Navigate replace to={destinoSeguro(volver ?? '/', usuario.rol)} />

  return (
    <div className={estilos.pagina}>
      <section className={estilos.tarjeta} aria-labelledby="titulo-crear-cuenta">
        <div className={estilos.encabezado}>
          <h1 id="titulo-crear-cuenta">Crear cuenta</h1>
          <p className="muted">Para seguir tus pedidos y comprar más rápido.</p>
        </div>
        <AvisoError error={registro.error} />
        <form
          className={estilos.formulario}
          onSubmit={formulario.handleSubmit((d) => registro.mutate(d))}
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
            etiqueta="Usuario"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            ayuda="Con él ingresas a la tienda."
            error={errors.usuario?.message}
            {...formulario.register('usuario')}
          />
          <Campo
            etiqueta="Correo"
            type="email"
            autoComplete="email"
            ayuda="Lo usamos para tus pedidos y para recuperar la contraseña."
            error={errors.correo?.message}
            {...formulario.register('correo')}
          />
          <Campo
            etiqueta="Contraseña"
            type="password"
            autoComplete="new-password"
            ayuda={AYUDA_CLAVE}
            error={errors.clave?.message}
            {...formulario.register('clave')}
          />
          <Campo
            etiqueta="Repite la contraseña"
            type="password"
            autoComplete="new-password"
            error={errors.confirmar?.message}
            {...formulario.register('confirmar')}
          />
          <Boton type="submit" tamano="grande" anchoCompleto cargando={registro.isPending}>
            Crear cuenta
          </Boton>
        </form>
        <div className={estilos.enlaces}>
          <Link to={conVolver('/ingresar', volver)}>¿Ya tienes cuenta? Ingresa</Link>
        </div>
      </section>
    </div>
  )
}
