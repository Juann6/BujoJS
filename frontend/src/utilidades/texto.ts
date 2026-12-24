/** "Ropa de niño" → "ropa-de-nino" (la API exige un slug para las categorías). */
export function slug(texto: string): string {
  return texto
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

/** Busca sin importar mayúsculas ni tildes. */
export function contiene(texto: string, busqueda: string): boolean {
  const normal = (t: string) =>
    t
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
  return normal(texto).includes(normal(busqueda))
}
