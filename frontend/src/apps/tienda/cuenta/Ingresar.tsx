import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { Link, Navigate, useSearchParams } from 'react-router'
import { z } from 'zod'

import { Aviso } from '../../../componentes/Aviso'
import { AvisoError } from '../../../componentes/AvisoError'
import { Boton } from '../../../componentes/Boton'
import { Campo } from '../../../componentes/Campo'
import { Cargando } from '../../../componentes/Cargando'
import { useSesion } from '../../../sesion/contexto'
import { conVolver, destinoSeguro } from '../../../sesion/roles'
import estilos from './Cuenta.module.css'

const esquema = z.object({
  usuario: z.string().trim().min(1, 'Escribe tu usuario.'),
  clave: z.string().min(1, 'Escribe tu contraseña.'),
})
type Datos = z.infer<typeof esquema>

/** T8: ingresar. Cada rol llega a su aplicación, o a la página que pidió si puede abrirla. */
export function Ingresar() {
  const { estado, usuario, ingresar } = useSesion()
  const [parametros] = useSearchParams()
  const volver = parametros.get('volver')
  const vencida = parametros.get('vencida') === '1'
  const formulario = useForm<Datos>({
    resolver: zodResolver(esquema),
    defaultValues: { usuario: '', clave: '' },
  })
  const { errors } = formulario.formState
  const ingreso = useMutation({
    mutationFn: (d: Datos) => ingresar(d.usuario, d.clave),
    onError: () => formulario.setValue('clave', ''),
  })

  // Al ingresar (o si ya había sesión) la redirección la hace este mismo render.
  if (usuario) return <Navigate replace to={destinoSeguro(volver, usuario.rol)} />
  if (estado === 'cargando') return <Cargando />

  return (
    <div className={estilos.pagina}>
      <section className={estilos.tarjeta} aria-labelledby="titulo-ingresar">
        <div className={estilos.encabezado}>
          <h1 id="titulo-ingresar">Ingresar</h1>
          <p className="muted">Con tu usuario y contraseña de Tienda Búho.</p>
        </div>
        {vencida && !ingreso.error && (
          <Aviso>Tu sesión venció. Ingresa de nuevo; tu carrito sigue guardado.</Aviso>
        )}
        <AvisoError error={ingreso.error} />
        <form
          className={estilos.formulario}
          onSubmit={formulario.handleSubmit((d) => ingreso.mutate(d))}
          noValidate
        >
          <Campo
            etiqueta="Usuario"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            error={errors.usuario?.message}
            {...formulario.register('usuario')}
          />
          <Campo
            etiqueta="Contraseña"
            type="password"
            autoComplete="current-password"
            error={errors.clave?.message}
            {...formulario.register('clave')}
          />
          <Boton type="submit" tamano="grande" anchoCompleto cargando={ingreso.isPending}>
            Ingresar
          </Boton>
        </form>
        <div className={estilos.enlaces}>
          <Link to="/recuperar-clave">¿Olvidaste tu contraseña?</Link>
          <Link to={conVolver('/crear-cuenta', volver)}>¿No tienes cuenta? Crea una</Link>
        </div>
      </section>
    </div>
  )
}
