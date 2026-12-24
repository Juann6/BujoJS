import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { z } from 'zod'

import { api, datos } from '../../../api/cliente'
import { Aviso } from '../../../componentes/Aviso'
import { AvisoError } from '../../../componentes/AvisoError'
import { Boton } from '../../../componentes/Boton'
import { Campo } from '../../../componentes/Campo'
import { useSesion } from '../../../sesion/contexto'
import { destinoSeguro } from '../../../sesion/roles'
import { useSalir } from '../../../sesion/useSalir'
import { AYUDA_CLAVE, claveNueva, erroresDeApi } from '../../../utilidades/formularios'
import estilos from './Cuenta.module.css'

const esquema = z
  .object({
    actual: z.string().min(1, 'Escribe tu contraseña actual.'),
    clave: claveNueva,
    confirmar: z.string(),
  })
  .refine((d) => d.clave === d.confirmar, {
    message: 'Las contraseñas no coinciden.',
    path: ['confirmar'],
  })
  .refine((d) => d.clave !== d.actual, {
    message: 'La contraseña nueva debe ser distinta de la actual.',
    path: ['clave'],
  })
type Datos = z.infer<typeof esquema>

/**
 * Cambiar la contraseña con sesión. Si es temporal (la puso un administrador), es lo único
 * que se puede hacer hasta cambiarla; después lleva a donde iba.
 */
export function CambiarClave() {
  const { usuario, recargarUsuario } = useSesion()
  const salirA = useSalir()
  const navegar = useNavigate()
  const [parametros] = useSearchParams()
  const temporal = Boolean(usuario?.debe_cambiar_clave)
  const formulario = useForm<Datos>({
    resolver: zodResolver(esquema),
    defaultValues: { actual: '', clave: '', confirmar: '' },
  })
  const { errors } = formulario.formState
  const cambio = useMutation({
    mutationFn: async (d: Datos) => {
      // Se guarda antes de releer el usuario: después ya no es temporal.
      const eraTemporal = temporal
      const respuesta = await datos(
        api.POST('/api/v1/auth/cambiar-clave/', { body: { actual: d.actual, nueva: d.clave } }),
      )
      const actualizado = await recargarUsuario()
      return { respuesta, actualizado, eraTemporal }
    },
    onSuccess: ({ actualizado, eraTemporal }) => {
      formulario.reset()
      if (eraTemporal)
        navegar(destinoSeguro(parametros.get('volver'), actualizado.rol), { replace: true })
    },
    onError: (error) =>
      erroresDeApi(error, formulario.setError, { actual: 'actual', nueva: 'clave' }),
  })

  return (
    <div className={estilos.pagina}>
      <section className={estilos.tarjeta} aria-labelledby="titulo-cambiar-clave">
        <div className={estilos.encabezado}>
          <h1 id="titulo-cambiar-clave">Cambiar contraseña</h1>
        </div>
        {temporal && (
          <Aviso>
            Tu contraseña es temporal: la puso un administrador. Elige una nueva para continuar.
          </Aviso>
        )}
        {cambio.data && !temporal && <Aviso tono="ok">{cambio.data.respuesta.detail}</Aviso>}
        <AvisoError error={cambio.error} />
        <form
          className={estilos.formulario}
          onSubmit={formulario.handleSubmit((d) => cambio.mutate(d))}
          noValidate
        >
          <Campo
            etiqueta={temporal ? 'Contraseña temporal' : 'Contraseña actual'}
            type="password"
            autoComplete="current-password"
            error={errors.actual?.message}
            {...formulario.register('actual')}
          />
          <Campo
            etiqueta="Contraseña nueva"
            type="password"
            autoComplete="new-password"
            ayuda={AYUDA_CLAVE}
            error={errors.clave?.message}
            {...formulario.register('clave')}
          />
          <Campo
            etiqueta="Repite la contraseña nueva"
            type="password"
            autoComplete="new-password"
            error={errors.confirmar?.message}
            {...formulario.register('confirmar')}
          />
          <Boton type="submit" tamano="grande" anchoCompleto cargando={cambio.isPending}>
            Cambiar contraseña
          </Boton>
        </form>
        <div className={estilos.enlaces}>
          {temporal ? (
            <button
              type="button"
              className={estilos.enlaceBoton}
              onClick={() => void salirA('/ingresar')}
            >
              No soy yo: salir
            </button>
          ) : (
            <Link to="/cuenta">Volver a mi cuenta</Link>
          )}
        </div>
      </section>
    </div>
  )
}
