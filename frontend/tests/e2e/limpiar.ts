import { execFileSync } from 'node:child_process'

/** Borra la base temporal de los recorridos (servidor_api.py --borrar). */
export default function limpiar() {
  execFileSync(process.env.E2E_PYTHON ?? 'python', ['tests/e2e/servidor_api.py', '--borrar'], {
    stdio: 'inherit',
  })
}
