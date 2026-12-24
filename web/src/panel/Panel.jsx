import { useEffect, useState } from 'react'
import { ROLES, get, post } from '../api.js'
import Agenda from './Agenda.jsx'
import Clientes from './Clientes.jsx'
import Reportes from './Reportes.jsx'
import Correos from './Correos.jsx'
import Equipo from './Equipo.jsx'
import Servicios from './Servicios.jsx'
import Ausencias from './Ausencias.jsx'
import Ajustes from './Ajustes.jsx'

const SECCIONES = [
  { id: 'agenda', texto: 'Agenda', roles: ['dueno', 'recepcion', 'barbero'], C: Agenda },
  { id: 'clientes', texto: 'Clientes', roles: ['dueno', 'recepcion', 'barbero'], C: Clientes },
  { id: 'reportes', texto: 'Reportes', roles: ['dueno', 'barbero'], C: Reportes },
  { id: 'ausencias', texto: 'Ausencias', roles: ['dueno', 'recepcion', 'barbero'], C: Ausencias },
  { id: 'correos', texto: 'Correos', roles: ['dueno', 'recepcion'], C: Correos },
  { id: 'equipo', texto: 'Equipo', roles: ['dueno'], C: Equipo },
  { id: 'servicios', texto: 'Servicios', roles: ['dueno'], C: Servicios },
  { id: 'ajustes', texto: 'Ajustes', roles: ['dueno', 'recepcion', 'barbero'], C: Ajustes },
]

function Login({ onEntrar, demo }) {
  const [correo, setCorreo] = useState('')
  const [clave, setClave] = useState('')
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  async function entrar(c = correo, k = clave) {
    setOcupado(true); setError('')
    try { onEntrar(await post('/api/auth/entrar', { correo: c, clave: k })) } catch (e) { setError(e.message) } finally { setOcupado(false) }
  }
  return (
    <div className="login-fondo">
      <form className="login" onSubmit={e => { e.preventDefault(); entrar() }}>
        <div className="logo" aria-hidden="true">✂</div>
        <h1>Panel del negocio</h1>
        {error && <p className="aviso error" role="alert">{error}</p>}
        <label>Correo<input type="email" required autoComplete="username" value={correo} onChange={e => setCorreo(e.target.value)} /></label>
        <label>Contraseña<input type="password" required autoComplete="current-password" value={clave} onChange={e => setClave(e.target.value)} /></label>
        <button className="btn grande" disabled={ocupado}>{ocupado ? 'Entrando…' : 'Entrar'}</button>
        {demo && <div className="demo-usuarios">
          <p>Demo: entra con un usuario de prueba para ver lo que puede hacer cada rol.</p>
          {[['Dueño', 'dueno@demo.mx'], ['Recepción', 'recepcion@demo.mx'], ['Barbero', 'carlos@demo.mx']].map(([r, c]) => (
            <button key={c} type="button" className="btn sec" disabled={ocupado} onClick={() => entrar(c, 'demo1234')}>{r}</button>
          ))}
          <p className="nota">Contraseña de los tres: demo1234</p>
        </div>}
        <a href="#/" className="enlace">← Página de reservas</a>
      </form>
    </div>
  )
}

export default function Panel({ seccion }) {
  const [usuario, setUsuario] = useState(undefined)
  const [demo, setDemo] = useState(false)
  const [menu, setMenu] = useState(false)

  useEffect(() => {
    get('/api/auth/yo').then(setUsuario).catch(() => setUsuario(null))
    get('/api/negocio').then(n => { setDemo(n.demo); document.title = `Panel · ${n.negocio.nombre}` }).catch(() => {})
  }, [])

  if (usuario === undefined) return <p className="cargando centro">Cargando…</p>
  if (!usuario) return <Login demo={demo} onEntrar={u => { setUsuario(u); window.location.hash = '#/panel/agenda' }} />

  const visibles = SECCIONES.filter(s => s.roles.includes(usuario.rol))
  const actual = visibles.find(s => s.id === seccion) || visibles[0]
  const Vista = actual.C
  async function salir() { await post('/api/auth/salir').catch(() => {}); setUsuario(null) }

  return (
    <div className="panel">
      <header className="barra">
        <button type="button" className="hamburguesa" aria-label="Menú" aria-expanded={menu} onClick={() => setMenu(!menu)}>☰</button>
        <a href="#/panel/agenda" className="marca"><span aria-hidden="true">✂</span> Agenda</a>
        <nav className={`nav ${menu ? 'abierto' : ''}`} aria-label="Secciones">
          {visibles.map(s => <a key={s.id} href={`#/panel/${s.id}`} className={s.id === actual.id ? 'activo' : ''} onClick={() => setMenu(false)}>{s.texto}</a>)}
        </nav>
        <div className="quien">
          <span><b>{usuario.nombre}</b><small>{ROLES[usuario.rol]}</small></span>
          <button type="button" className="btn sec chico" onClick={salir}>Salir</button>
        </div>
      </header>
      {demo && <div className="banda-demo">Demo con datos ficticios: se restablecen cada 24 horas. Los correos no se envían, quedan en la sección Correos.</div>}
      <main className="contenido"><Vista usuario={usuario} demo={demo} /></main>
    </div>
  )
}
