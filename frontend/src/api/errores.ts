/**
 * Error único para toda respuesta fallida de la API.
 * La API siempre responde { detail, codigo, campos?, espera_segundos? }.
 */
export const MENSAJE_SIN_PERMISO = 'No tienes permiso para esto.'
export const MENSAJE_SIN_CONEXION =
  'No pudimos conectar con la tienda. Revisa tu conexión e inténtalo de nuevo.'
export const MENSAJE_GENERICO = 'Algo salió mal. Inténtalo de nuevo en un momento.'

export type CamposConError = Record<string, string[]>

export class ErrorApi extends Error {
  readonly estado: number
  readonly codigo: string
  readonly campos: CamposConError
  readonly esperaSegundos: number | null

  constructor(opciones: {
    estado: number
    detail: string
    codigo: string
    campos?: CamposConError
    esperaSegundos?: number | null
  }) {
    super(opciones.detail)
    this.name = 'ErrorApi'
    this.estado = opciones.estado
    this.codigo = opciones.codigo
    this.campos = opciones.campos ?? {}
    this.esperaSegundos = opciones.esperaSegundos ?? null
  }

  get detail(): string {
    return this.message
  }

  /** El primer error de un campo, para mostrarlo junto a él. */
  errorDe(campo: string): string | undefined {
    return this.campos[campo]?.[0]
  }
}

function aCampos(valor: unknown): CamposConError {
  if (!valor || typeof valor !== 'object' || Array.isArray(valor)) return {}
  const campos: CamposConError = {}
  for (const [clave, mensajes] of Object.entries(valor)) {
    if (Array.isArray(mensajes)) campos[clave] = mensajes.map(String)
    else if (typeof mensajes === 'string') campos[clave] = [mensajes]
    else if (mensajes && typeof mensajes === 'object') campos[clave] = [JSON.stringify(mensajes)]
  }
  return campos
}

/**
 * El 403 genérico de DRF ("No tiene permiso…", en el idioma que sea) se cambia por un texto claro.
 * Los 403 con explicación propia de la API (por ejemplo, el límite de descuento del vendedor) se dejan.
 */
function esPermisoGenerico(detail: string): boolean {
  return detail === MENSAJE_GENERICO || /tiene permiso|have permission/i.test(detail)
}

/** Convierte el cuerpo de una respuesta fallida en ErrorApi. */
export function errorDesdeRespuesta(estado: number, cuerpo: unknown): ErrorApi {
  const datos = (cuerpo && typeof cuerpo === 'object' ? cuerpo : {}) as Record<string, unknown>
  const codigo = typeof datos.codigo === 'string' ? datos.codigo : `http_${estado}`
  let detail = typeof datos.detail === 'string' && datos.detail ? datos.detail : MENSAJE_GENERICO
  if (estado === 403 && codigo !== 'debe_cambiar_clave' && esPermisoGenerico(detail)) {
    detail = MENSAJE_SIN_PERMISO
  }
  return new ErrorApi({
    estado,
    detail,
    codigo,
    campos: aCampos(datos.campos),
    esperaSegundos: typeof datos.espera_segundos === 'number' ? datos.espera_segundos : null,
  })
}

export function errorSinConexion(): ErrorApi {
  return new ErrorApi({ estado: 0, detail: MENSAJE_SIN_CONEXION, codigo: 'sin_conexion' })
}

/** Mensaje para mostrar de cualquier error (ErrorApi u otro). */
export function mensajeDeError(error: unknown): string {
  if (error instanceof ErrorApi) return error.detail
  return MENSAJE_GENERICO
}
