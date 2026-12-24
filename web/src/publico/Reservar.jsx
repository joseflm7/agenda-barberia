import { useEffect, useMemo, useState } from 'react'
import { cap, fechaLarga, get, hora, pesos, post } from '../api.js'
import Horario from './Horario.jsx'

export function Encabezado({ negocio, demo }) {
  return (
    <>
      {demo && <div className="banda-demo">Demo con datos ficticios · <a href="#/panel">Entra al panel del negocio</a> para ver la agenda, los reportes y los correos</div>}
      <header className="hero">
        <div className="hero-in">
          <div className="logo" aria-hidden="true">✂</div>
          <div>
            <h1>{negocio?.nombre || 'Barbería'}</h1>
            <p>{negocio?.lema}</p>
            {negocio && <p className="hero-datos">{negocio.direccion} · <a className="sin-corte" href={`tel:${negocio.telefono.replace(/\D/g, '')}`}>{negocio.telefono}</a></p>}
          </div>
        </div>
      </header>
    </>
  )
}

const PASOS = ['Servicio', 'Barbero', 'Día y hora', 'Tus datos']

export default function Reservar() {
  const [info, setInfo] = useState(null)
  const [error, setError] = useState('')
  const [paso, setPaso] = useState(0)
  const [servicio, setServicio] = useState(null)
  const [barbero, setBarbero] = useState(null)      // null = con quien esté libre
  const [inicio, setInicio] = useState(null)
  const [datos, setDatos] = useState({ nombre: '', telefono: '', correo: '', notas: '', sitio_web: '' })
  const [enviando, setEnviando] = useState(false)
  const [hecha, setHecha] = useState(null)

  useEffect(() => { get('/api/negocio').then(setInfo).catch(e => setError(e.message)) }, [])
  useEffect(() => { document.title = info ? `Reserva tu cita · ${info.negocio.nombre}` : 'Reserva tu cita' }, [info])

  const barberos = useMemo(() => info?.barberos.filter(b => !servicio || b.servicios.includes(servicio.id)) || [], [info, servicio])
  const nombreBarbero = id => info?.barberos.find(b => b.id === id)?.nombre

  async function confirmar(e) {
    e.preventDefault()
    setEnviando(true); setError('')
    try {
      const r = await post('/api/reservas', { servicio_id: servicio.id, barbero_id: barbero, inicio, ...datos })
      setHecha(r)
    } catch (err) {
      setError(err.message)
      if (err.status === 409) { setInicio(null); setPaso(2) }
    } finally { setEnviando(false) }
  }

  if (hecha) return (
    <div className="publico">
      <Encabezado negocio={info?.negocio} demo={info?.demo} />
      <main className="caja">
        <div className="tarjeta exito">
          <div className="palomita" aria-hidden="true">✓</div>
          <h2>¡Listo, {hecha.cliente.split(' ')[0]}! Tu cita quedó apartada</h2>
          <dl className="resumen">
            <dt>Servicio</dt><dd>{hecha.servicio}</dd>
            <dt>Con</dt><dd>{hecha.barbero}</dd>
            <dt>Cuándo</dt><dd>{cap(fechaLarga(hecha.inicio))}, {hora(hecha.inicio)} h</dd>
            <dt>Precio</dt><dd>{pesos(hecha.precio_centavos)}</dd>
          </dl>
          <div className="botones">
            <a className="btn" href={`/api/citas/${hecha.token}/calendario.ics`}>Agregar a mi calendario</a>
            <a className="btn sec" href={`#/cita/${hecha.token}`}>Ver, cambiar o cancelar</a>
          </div>
          <p className="nota">{datos.correo ? `Te mandamos la confirmación a ${datos.correo} y un recordatorio un día antes.` : 'Guarda este enlace para cambiar o cancelar tu cita.'}
            {info?.demo && ' En la demo, el correo aparece en el panel del negocio, sección Correos.'}</p>
          <button type="button" className="enlace" onClick={() => { setHecha(null); setPaso(0); setServicio(null); setBarbero(null); setInicio(null) }}>Hacer otra reserva</button>
        </div>
      </main>
    </div>
  )

  return (
    <div className="publico">
      <Encabezado negocio={info?.negocio} demo={info?.demo} />
      <main className="caja">
        <ol className="pasos" aria-label="Pasos de la reserva">
          {PASOS.map((p, i) => (
            <li key={p} className={i === paso ? 'activo' : i < paso ? 'hecho' : ''}>
              <button type="button" disabled={i > paso} onClick={() => setPaso(i)}><span>{i + 1}</span>{p}</button>
            </li>
          ))}
        </ol>
        {error && <p className="aviso error" role="alert">{error}</p>}
        {!info ? <p className="cargando">Cargando…</p> : (
          <section className="tarjeta">
            {paso === 0 && <>
              <h2>¿Qué te vas a hacer?</h2>
              <div className="lista-opciones">
                {info.servicios.map(s => (
                  <button key={s.id} type="button" className={`opcion ${servicio?.id === s.id ? 'activo' : ''}`}
                          onClick={() => { setServicio(s); setInicio(null); if (barbero && !info.barberos.find(b => b.id === barbero)?.servicios.includes(s.id)) setBarbero(null); setPaso(1) }}>
                    <span className="op-tit">{s.nombre}<b>{pesos(s.precio_centavos)}</b></span>
                    <span className="op-desc">{s.descripcion}</span>
                    <span className="op-meta">{s.duracion_min} min</span>
                  </button>
                ))}
              </div>
            </>}
            {paso === 1 && <>
              <h2>¿Con quién?</h2>
              <div className="lista-opciones">
                <button type="button" className={`opcion ${barbero === null ? 'activo' : ''}`} onClick={() => { setBarbero(null); setInicio(null); setPaso(2) }}>
                  <span className="op-tit">Con quien esté libre</span>
                  <span className="op-desc">Te mostramos todos los horarios disponibles.</span>
                </button>
                {barberos.map(b => (
                  <button key={b.id} type="button" className={`opcion con-avatar ${barbero === b.id ? 'activo' : ''}`}
                          onClick={() => { setBarbero(b.id); setInicio(null); setPaso(2) }}>
                    <span className="avatar" style={{ background: b.color }} aria-hidden="true">{b.nombre.split(' ').map(x => x[0]).slice(0, 2).join('')}</span>
                    <span><span className="op-tit">{b.nombre}</span><span className="op-desc">{b.bio}</span></span>
                  </button>
                ))}
              </div>
            </>}
            {paso === 2 && <>
              <h2>Elige día y hora</h2>
              <p className="sub">{servicio.nombre} · {servicio.duracion_min} min · {barbero ? nombreBarbero(barbero) : 'con quien esté libre'}</p>
              <Horario servicio={servicio.id} barbero={barbero} valor={inicio}
                       rutaDias={`/api/dias?servicio=${servicio.id}${barbero ? `&barbero=${barbero}` : ''}`}
                       rutaHoras={f => `/api/disponibilidad?servicio=${servicio.id}&fecha=${f}${barbero ? `&barbero=${barbero}` : ''}`}
                       onElegir={v => { setInicio(v); setError(''); setPaso(3) }} />
            </>}
            {paso === 3 && <form onSubmit={confirmar} className="form">
              <h2>Tus datos</h2>
              <p className="sub">{servicio.nombre} · {fechaLarga(inicio)}, {hora(inicio)} h · {barbero ? nombreBarbero(barbero) : 'con quien esté libre'} · {pesos(servicio.precio_centavos)}</p>
              <label>Nombre<input required minLength={2} maxLength={80} autoComplete="name" value={datos.nombre} onChange={e => setDatos({ ...datos, nombre: e.target.value })} /></label>
              <label>Teléfono (10 dígitos)<input required inputMode="tel" autoComplete="tel" placeholder="287 123 4567" value={datos.telefono} onChange={e => setDatos({ ...datos, telefono: e.target.value })} /></label>
              <label>Correo <span className="opcional">(opcional: para la confirmación y el recordatorio)</span>
                <input type="email" autoComplete="email" value={datos.correo} onChange={e => setDatos({ ...datos, correo: e.target.value })} /></label>
              <label>Algo que debamos saber <span className="opcional">(opcional)</span>
                <textarea rows={2} maxLength={300} value={datos.notas} onChange={e => setDatos({ ...datos, notas: e.target.value })} /></label>
              <label className="trampa" aria-hidden="true">Sitio web<input tabIndex={-1} autoComplete="off" value={datos.sitio_web} onChange={e => setDatos({ ...datos, sitio_web: e.target.value })} /></label>
              <button className="btn grande" disabled={enviando}>{enviando ? 'Apartando…' : 'Confirmar cita'}</button>
              <p className="nota">Puedes cambiar o cancelar en línea hasta {info.negocio.cancelar_hasta_h} horas antes.</p>
            </form>}
          </section>
        )}
        <footer className="pie"><a href="#/panel">Panel del negocio</a></footer>
      </main>
    </div>
  )
}
