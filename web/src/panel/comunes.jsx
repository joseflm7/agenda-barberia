import { useCallback, useEffect, useRef, useState } from 'react'
import { get } from '../api.js'

export function Modal({ titulo, onCerrar, children, ancho }) {
  const ref = useRef(null)
  useEffect(() => {
    const d = ref.current
    if (d && !d.open) d.showModal()
    return () => d?.open && d.close()
  }, [])
  return (
    <dialog ref={ref} className="modal" style={ancho ? { maxWidth: ancho } : undefined} onCancel={e => { e.preventDefault(); onCerrar() }}
            onClick={e => { if (e.target === ref.current) onCerrar() }} aria-labelledby="modal-titulo">
      <div className="modal-barra"><h2 id="modal-titulo">{titulo}</h2><button type="button" className="x" onClick={onCerrar} aria-label="Cerrar">×</button></div>
      <div className="modal-cuerpo">{children}</div>
    </dialog>
  )
}

// Carga datos de la API; `recarga()` vuelve a pedirlos.
export function useCarga(ruta) {
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  const [n, setN] = useState(0)
  useEffect(() => {
    if (!ruta) return
    let vivo = true
    setError('')
    get(ruta).then(d => vivo && setDatos(d)).catch(e => vivo && setError(e.message))
    return () => { vivo = false }
  }, [ruta, n])
  const recarga = useCallback(() => setN(x => x + 1), [])
  return { datos, error, recarga, setDatos }
}

export function Error({ texto }) {
  return texto ? <p className="aviso error" role="alert">{texto}</p> : null
}

export function Iniciales({ nombre, color, chico }) {
  return <span className={`avatar ${chico ? 'chico' : ''}`} style={{ background: color }} aria-hidden="true">
    {nombre.split(' ').map(x => x[0]).slice(0, 2).join('')}</span>
}
