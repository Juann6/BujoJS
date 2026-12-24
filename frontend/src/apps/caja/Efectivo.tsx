import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { api, datos } from '../../api/cliente'
import { guardarTurno, useTurno, type Turno } from '../../caja/api'
import { Aviso } from '../../componentes/Aviso'
import { AvisoError } from '../../componentes/AvisoError'
import { Boton } from '../../componentes/Boton'
import { Campo } from '../../componentes/Campo'
import { Tabla, type Columna } from '../../componentes/Tabla'
import { formatearHora } from '../../tienda/pedido'
import { deCentavos, leerPesos } from '../../utilidades/dinero'
import { formatearPesos } from '../../utilidades/pesos'
import estilos from '../../estilos/pantallas.module.css'

type Movimiento = Turno['movimientos'][number]
type Tipo = Movimiento['tipo']

const TIPOS: { valor: Tipo; texto: string; ayuda: string }[] = [
  {
    valor: 'RETIRO',
    texto: 'Retiro',
    ayuda: 'Sale efectivo de la caja (consignación, pago a un proveedor).',
  },
  {
    valor: 'INGRESO',
    texto: 'Entrada',
    ayuda: 'Entra efectivo a la caja (más sencillo para dar cambio).',
  },
]

/** C7. Entradas y retiros de efectivo del turno, con su motivo. */
export function Efectivo() {
  const consultas = useQueryClient()
  const turno = useTurno().data
  const [tipo, setTipo] = useState<Tipo>('RETIRO')
  const [monto, setMonto] = useState('')
  const [motivo, setMotivo] = useState('')
  const [errores, setErrores] = useState<{ monto?: string; motivo?: string }>({})
  const [listo, setListo] = useState<string>()

  const registrar = useMutation({
    mutationFn: (cuerpo: { tipo: Tipo; monto: string; motivo: string }) =>
      datos(
        api.POST('/api/v1/caja/turnos/{id}/movimientos/', {
          params: { path: { id: turno?.id ?? 0 } },
          body: cuerpo,
        }),
      ),
    onSuccess: (actualizado, cuerpo) => {
      guardarTurno(consultas, actualizado)
      setListo(
        `${cuerpo.tipo === 'RETIRO' ? 'Retiro' : 'Entrada'} de ${formatearPesos(cuerpo.monto)} registrado.`,
      )
      setMonto('')
      setMotivo('')
    },
  })

  function enviar(evento: FormEvent) {
    evento.preventDefault()
    setListo(undefined)
    const centavos = leerPesos(monto)
    const nuevos = {
      monto: centavos ? undefined : 'Escribe un valor mayor que cero.',
      motivo: motivo.trim() ? undefined : 'Escribe el motivo.',
    }
    setErrores(nuevos)
    if (nuevos.monto || nuevos.motivo || !centavos) return
    registrar.mutate({ tipo, monto: deCentavos(centavos), motivo: motivo.trim() })
  }

  const columnas: Columna<Movimiento>[] = [
    { clave: 'hora', titulo: 'Hora', celda: (m) => formatearHora(m.fecha) },
    { clave: 'tipo', titulo: 'Tipo', celda: (m) => (m.tipo === 'RETIRO' ? 'Retiro' : 'Entrada') },
    { clave: 'monto', titulo: 'Valor', alinear: 'num', celda: (m) => formatearPesos(m.monto) },
    { clave: 'motivo', titulo: 'Motivo', celda: (m) => m.motivo },
    { clave: 'usuario', titulo: 'Registró', celda: (m) => m.usuario },
  ]

  return (
    <div className={estilos.pagina}>
      <h1 className={estilos.titulo}>Entradas y retiros de efectivo</h1>
      <div className={estilos.dosColumnas}>
        <section className={estilos.tarjeta} aria-label="Movimientos del turno">
          <Tabla
            titulo="Movimientos de efectivo del turno"
            columnas={columnas}
            filas={turno?.movimientos ?? []}
            claveFila={(m) => m.id}
            vacio="Sin entradas ni retiros en este turno."
          />
        </section>
        <form className={`${estilos.tarjeta} ${estilos.formulario}`} onSubmit={enviar} noValidate>
          <fieldset className={estilos.metodos}>
            <legend>Tipo</legend>
            {TIPOS.map((t) => (
              <label key={t.valor} className={estilos.metodo}>
                <input
                  type="radio"
                  name="tipo"
                  checked={tipo === t.valor}
                  onChange={() => setTipo(t.valor)}
                />
                {t.texto}
              </label>
            ))}
          </fieldset>
          <p className={estilos.ayuda}>{TIPOS.find((t) => t.valor === tipo)?.ayuda}</p>
          <Campo
            etiqueta="Valor"
            inputMode="numeric"
            autoComplete="off"
            value={monto}
            onChange={(e) => setMonto(e.target.value)}
            error={errores.monto}
          />
          <Campo
            etiqueta="Motivo"
            value={motivo}
            onChange={(e) => setMotivo(e.target.value)}
            error={errores.motivo}
          />
          <AvisoError error={registrar.error} />
          {listo && <Aviso tono="ok">{listo}</Aviso>}
          <Boton type="submit" cargando={registrar.isPending}>
            Registrar
          </Boton>
        </form>
      </div>
    </div>
  )
}
