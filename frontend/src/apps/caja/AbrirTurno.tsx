import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'

import { api, datos } from '../../api/cliente'
import { guardarTurno } from '../../caja/api'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { deCentavos, leerPesos } from '../../utilidades/dinero'
import { useFocoInicial } from '../../utilidades/foco'
import estilos from '../../estilos/pantallas.module.css'

/** C1. Sin turno abierto no se puede cobrar: se abre con el efectivo que hay en la caja. */
export function AbrirTurno() {
  const consultas = useQueryClient()
  const navegar = useNavigate()
  const campo = useFocoInicial<HTMLInputElement>()
  const [texto, setTexto] = useState('')
  const [aviso, setAviso] = useState<string>()
  const abrir = useMutation({
    mutationFn: (centavos: number) =>
      datos(api.POST('/api/v1/caja/turnos/', { body: { efectivo_inicial: deCentavos(centavos) } })),
    onSuccess: (turno) => {
      guardarTurno(consultas, turno)
      void navegar('/caja', { replace: true })
    },
  })

  function enviar(evento: FormEvent) {
    evento.preventDefault()
    const centavos = leerPesos(texto)
    if (centavos === null) {
      setAviso('Escribe cuánto efectivo hay en la caja (0 si no hay).')
      return
    }
    setAviso(undefined)
    abrir.mutate(centavos)
  }

  return (
    <div className={`${estilos.pagina} ${estilos.angosta}`}>
      <h1 className={estilos.titulo}>Abrir turno</h1>
      <form className={`${estilos.tarjeta} ${estilos.formulario}`} onSubmit={enviar} noValidate>
        <p className={estilos.ayuda}>
          Cuenta el efectivo que hay en la caja antes de empezar a vender. Al cerrar el turno
          contarás de nuevo.
        </p>
        <AvisoError error={abrir.error} />
        <Campo
          etiqueta="Efectivo en la caja al empezar"
          inputMode="numeric"
          autoComplete="off"
          ref={campo}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          error={aviso}
          placeholder="Por ejemplo 100.000"
        />
        <Boton type="submit" tamano="grande" cargando={abrir.isPending}>
          Abrir turno
        </Boton>
      </form>
    </div>
  )
}
