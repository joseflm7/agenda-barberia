import { useEffect, useState } from 'react'
import { cap, diaMes, diaSemanaCorto, fechaLarga, get, mesCorto } from '../api.js'

// Tira de días con lugar + rejilla de horas libres. `rutaHoras(fecha)` devuelve la URL de disponibilidad.
export default function Horario({ servicio, barbero, rutaDias, rutaHoras, valor, onElegir }) {
  const [dias, setDias] = useState(null)
  const [fecha, setFecha] = useState(valor?.slice(0, 10) || null)
  const [horas, setHoras] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    setDias(null)
    get(rutaDias).then(d => {
      setDias(d)
      setFecha(f => (f && d.some(x => x.fecha === f && x.libres > 0)) ? f : (d.find(x => x.libres > 0)?.fecha || null))
    }).catch(e => setError(e.message))
  }, [rutaDias])

  useEffect(() => {
    if (!fecha) return
    setHoras(null)
    get(rutaHoras(fecha)).then(r => setHoras(r.horas)).catch(e => setError(e.message))
  }, [fecha, servicio, barbero])   // eslint-disable-line react-hooks/exhaustive-deps

  if (error) return <p className="aviso error">{error}</p>
  if (!dias) return <p className="cargando">Buscando horarios…</p>
  if (!dias.some(d => d.libres > 0)) return <p className="aviso">No hay horarios libres en los próximos días. Prueba con otro barbero o llámanos.</p>

  const manana = horas?.filter(h => h.hora < '12:00') || []
  const tarde = horas?.filter(h => h.hora >= '12:00' && h.hora < '17:00') || []
  const noche = horas?.filter(h => h.hora >= '17:00') || []
  return (
    <div className="horario">
      <div className="dias" role="listbox" aria-label="Elige el día">
        {dias.map(d => (
          <button key={d.fecha} type="button" role="option" aria-selected={d.fecha === fecha} disabled={!d.libres}
                  className={`dia ${d.fecha === fecha ? 'activo' : ''}`} onClick={() => setFecha(d.fecha)}
                  title={d.libres ? `${d.libres} horarios libres` : 'Sin lugar'}>
            <span className="dsem">{diaSemanaCorto(d.fecha)}</span>
            <span className="dnum">{diaMes(d.fecha)}</span>
            <span className="dmes">{d.libres ? mesCorto(d.fecha) : 'lleno'}</span>
          </button>
        ))}
      </div>
      {fecha && <h3 className="subt">{cap(fechaLarga(fecha))}</h3>}
      {!horas ? <p className="cargando">Cargando horas…</p> : !horas.length ? <p className="aviso">Ese día ya no hay lugar.</p> : (
        [['Mañana', manana], ['Tarde', tarde], ['Noche', noche]].filter(([, l]) => l.length).map(([titulo, lista]) => (
          <div key={titulo} className="bloque-horas">
            <span className="etq">{titulo}</span>
            <div className="horas">
              {lista.map(h => {
                const v = `${fecha}T${h.hora}`
                return <button key={h.hora} type="button" className={`hora ${valor === v ? 'activo' : ''}`}
                               onClick={() => onElegir(v, h.barberos)}>{h.hora}</button>
              })}
            </div>
          </div>
        ))
      )}
    </div>
  )
}
