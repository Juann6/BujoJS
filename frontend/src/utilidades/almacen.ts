/** localStorage seguro: si no hay almacenamiento (modo privado, cuota llena), no falla. */
export function leerJson<T>(clave: string, porDefecto: T): T {
  try {
    const texto = localStorage.getItem(clave)
    return texto === null ? porDefecto : (JSON.parse(texto) as T)
  } catch {
    return porDefecto
  }
}

export function guardarJson(clave: string, valor: unknown): void {
  try {
    localStorage.setItem(clave, JSON.stringify(valor))
  } catch {
    /* sin almacenamiento: el dato vive solo en memoria */
  }
}

export function borrarClave(clave: string): void {
  try {
    localStorage.removeItem(clave)
  } catch {
    /* nada que borrar */
  }
}
