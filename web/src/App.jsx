import { useEffect, useState } from 'react'
import Reservar from './publico/Reservar.jsx'
import MiCita from './publico/MiCita.jsx'
import Panel from './panel/Panel.jsx'

// Rutas con # para que funcionen en cualquier hosting: #/ (reservar), #/cita/<token>, #/panel/<sección>
function ruta() {
  const h = window.location.hash.replace(/^#\/?/, '')
  const [primera, ...resto] = h.split('/')
  return { primera, resto }
}

export default function App() {
  const [r, setR] = useState(ruta())
  useEffect(() => {
    const cambia = () => { setR(ruta()); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', cambia)
    return () => window.removeEventListener('hashchange', cambia)
  }, [])
  if (r.primera === 'cita' && r.resto[0]) return <MiCita token={r.resto[0]} />
  if (r.primera === 'panel') return <Panel seccion={r.resto[0] || 'agenda'} />
  return <Reservar />
}
