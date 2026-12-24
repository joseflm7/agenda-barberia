import { useEffect, useState } from 'react'
import { ESTADOS, cap, fechaLarga, get, hora, pesos, post } from '../api.js'
import Horario from './Horario.jsx'
import { Encabezado } from './Reservar.jsx'

// Página que el cliente abre desde su correo para ver, cambiar o cancelar su cita.
export default function MiCita({ token }) {
  const [info, setInfo] = useState(null)
  const [cita, setCita] = useState(null)
  const [error, setError] = useState('')
  const [modo, setModo] = useState('ver')   // ver | cambiar | cancelar
  const [nueva, setNueva] = useState(null)
  const [ocupado, setOcupado] = useState(false)
  const [aviso, setAviso] = useState('')

  useEffect(() => {
    get('/api/negocio').then(setInfo).catch(() => {})
    get(`/api/citas/${token}`).then(setCita).catch(e => setError(e.message))
  }, [token])

  async function accion(fn, mensaje) {
    setOcupado(true); setError('')
    try { setCita(await fn()); setModo('ver'); setNueva(null); setAviso(mensaje) } catch (e) { setError(e.message) } finally { setOcupado(false) }
  }

  const estado = cita ? ESTADOS[cita.estado] : null
  return (
    <div className="publico">
      <Encabezado negocio={info?.negocio} demo={info?.demo} />
      <main className="caja">
        {error && <p className="aviso error" role="alert">{error}</p>}
        {aviso && <p className="aviso ok" role="status">{aviso}</p>}
        {!cita ? (!error && <p className="cargando">Cargando tu cita…</p>) : (
          <section className="tarjeta">
            <h2>Tu cita <span className={`estado ${estado.clase}`}>{estado.texto}</span></h2>
            <dl className="resumen">
              <dt>Servicio</dt><dd>{cita.servicio}</dd>
              <dt>Con</dt><dd>{cita.barbero}</dd>
              <dt>Cuándo</dt><dd>{cap(fechaLarga(cita.inicio))}, {hora(cita.inicio)} h</dd>
              <dt>Precio</dt><dd>{pesos(cita.precio_centavos)}</dd>
            </dl>
            {modo === 'ver' && <div className="botones">
              {cita.estado === 'confirmada' && <a className="btn sec" href={`/api/citas/${token}/calendario.ics`}>Agregar a mi calendario</a>}
              {cita.se_puede_cambiar && <>
                <button type="button" className="btn" onClick={() => { setModo('cambiar'); setAviso('') }}>Cambiar día u hora</button>
                <button type="button" className="btn peligro" onClick={() => { setModo('cancelar'); setAviso('') }}>Cancelar cita</button>
              </>}
            </div>}
            {cita.estado === 'confirmada' && !cita.se_puede_cambiar && <p className="nota">Ya no se puede cambiar en línea. Si necesitas algo, llámanos al {info?.negocio.telefono}.</p>}
            {cita.estado === 'cancelada' && <p className="nota"><a href="#/">Reservar otra cita</a></p>}
            {modo === 'cancelar' && <div className="confirmar">
              <p>¿Seguro que quieres cancelar tu cita del {fechaLarga(cita.inicio)} a las {hora(cita.inicio)}?</p>
              <div className="botones">
                <button type="button" className="btn peligro" disabled={ocupado}
                        onClick={() => accion(() => post(`/api/citas/${token}/cancelar`), 'Tu cita se canceló. El horario quedó libre para alguien más.')}>Sí, cancelar</button>
                <button type="button" className="btn sec" onClick={() => setModo('ver')}>No, conservarla</button>
              </div>
            </div>}
            {modo === 'cambiar' && <div>
              <h3 className="subt">Elige el nuevo horario con {cita.barbero}</h3>
              <Horario servicio={cita.servicio_id} barbero={cita.barbero_id} valor={nueva}
                       rutaDias={`/api/dias?servicio=${cita.servicio_id}&barbero=${cita.barbero_id}`}
                       rutaHoras={f => `/api/citas/${token}/disponibilidad?fecha=${f}&barbero=${cita.barbero_id}`}
                       onElegir={v => setNueva(v)} />
              <div className="botones">
                <button type="button" className="btn" disabled={!nueva || ocupado}
                        onClick={() => accion(() => post(`/api/citas/${token}/cambiar`, { inicio: nueva }), 'Listo, tu cita cambió de horario.')}>
                  {nueva ? `Cambiar al ${fechaLarga(nueva)}, ${hora(nueva)} h` : 'Elige un horario'}</button>
                <button type="button" className="btn sec" onClick={() => { setModo('ver'); setNueva(null) }}>Volver</button>
              </div>
            </div>}
          </section>
        )}
        <footer className="pie"><a href="#/">Reservar otra cita</a></footer>
      </main>
    </div>
  )
}
