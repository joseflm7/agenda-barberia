import { useState } from 'react'
import { fechaCorta, hora } from '../api.js'
import { Error, useCarga } from './comunes.jsx'

const TIPOS = { confirmacion: 'Confirmación', recordatorio: 'Recordatorio', cambio: 'Cambio', cancelacion: 'Cancelación' }
const ESTADO = { enviado: ['Enviado', 'e-ok'], en_bandeja: ['En bandeja', 'e-conf'], error: ['Error', 'e-falta'] }

// Lo que se le manda (o se le mandaría) a cada cliente. Sin SMTP configurado, los correos se quedan aquí.
export default function Correos({ demo }) {
  const { datos, error } = useCarga('/api/panel/correos')
  const [abierto, setAbierto] = useState(null)
  return (
    <div>
      <div className="encabezado-seccion"><h2>Correos a clientes</h2></div>
      <p className="nota">Confirmaciones, recordatorios ({demo ? 'un día antes' : 'antes de cada cita'}), cambios y cancelaciones.
        {demo && ' En la demo no se envían: se muestran aquí tal como los recibiría el cliente.'}</p>
      <Error texto={error} />
      <div className="correos">
        <ul className="lista-correos">
          {!datos ? <li className="cargando">Cargando…</li> : datos.map(c => (
            <li key={c.id}><button type="button" className={abierto === c.id ? 'activo' : ''} onClick={() => setAbierto(c.id)}>
              <span className="c-tipo">{TIPOS[c.tipo]} <span className={`estado ${ESTADO[c.estado][1]}`}>{ESTADO[c.estado][0]}</span></span>
              <b>{c.asunto}</b><small>{c.para} · {fechaCorta(c.creado)} {hora(c.creado)}</small>
            </button></li>
          ))}
          {datos && !datos.length && <li className="vacio">Todavía no hay correos.</li>}
        </ul>
        <div className="vista-correo">
          {abierto ? <iframe title="Vista del correo" sandbox="" src={`/api/panel/correos/${abierto}`} /> : <p className="vacio">Elige un correo para verlo.</p>}
        </div>
      </div>
    </div>
  )
}
