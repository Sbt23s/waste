import React, { useState } from 'react'
import { api, send, usePoll, Msg } from '../api.jsx'

export function IotPage() {
  const [s, setS] = useState(null), [devs, setDevs] = useState([]), [bins, setBins] = useState([]), [nd, setNd] = useState({ name: '', kind: 'esp32', bin_id: '' }), [err, setErr] = useState(''), [map, setMap] = useState(null), [show, setShow] = useState({})
  const load = async () => { const st = await api('/iot/status'); setS(st); setDevs(await api('/iot/devices')); setMap(m => m || st.servo_map); try { setBins(await api('/ops/bins')) } catch { } }
  usePoll(load, 4000)
  const run = async f => { setErr(''); try { await f(); load() } catch (e) { setErr(e.message) } }
  if (!s) return <p>Loading…</p>
  const origin = location.origin
  return (<>
    <h1>IoT & Auto-segregation</h1><p className="sub">ESP32 / Raspberry Pi devices send camera frames and sensor values with their API key and get servo commands back.</p>
    <div className="card row" style={{ justifyContent: 'space-between', borderColor: s.safety_stop ? '#dc2626' : '' }}>
      <div><h3 style={{ margin: 0 }}>Safety stop: {s.safety_stop ? <span style={{ color: '#dc2626' }}>ENGAGED — all servo commands blocked</span> : 'released'}</h3><span className="sub">Engaging queues a STOP command to every device. Devices also auto-stop on bin overflow.</span></div>
      <button className={'btn ' + (s.safety_stop ? '' : 'red')} onClick={() => run(() => send('/iot/safety-stop', 'POST', { on: !s.safety_stop }))}>{s.safety_stop ? 'Release safety stop' : '⛔ EMERGENCY STOP'}</button></div>
    <Msg e={err} />
    <div className="card" style={{ marginTop: 16 }}><h3 style={{ marginTop: 0 }}>Devices</h3>
      <div className="row"><input style={{ width: 160 }} placeholder="Device name" value={nd.name} onChange={e => setNd({ ...nd, name: e.target.value })} />
        <select value={nd.kind} onChange={e => setNd({ ...nd, kind: e.target.value })}><option value="esp32">ESP32</option><option value="raspberry_pi">Raspberry Pi</option><option value="other">Other</option></select>
        <select value={nd.bin_id} onChange={e => setNd({ ...nd, bin_id: e.target.value })}><option value="">no bin</option>{bins.map(b => <option key={b.id} value={b.id}>{b.name}</option>)}</select>
        <button className="btn" onClick={() => run(async () => { await send('/iot/devices', 'POST', { ...nd, bin_id: nd.bin_id ? +nd.bin_id : null }); setNd({ name: '', kind: 'esp32', bin_id: '' }) })}>Add device</button></div>
      <table style={{ marginTop: 10 }}><thead><tr><th>Name</th><th>Type</th><th>Bin</th><th>Status</th><th>Last seen</th><th>API key</th><th /></tr></thead><tbody>
        {devs.map(d => <tr key={d.id}><td>{d.name}</td><td>{d.kind}</td><td>{bins.find(b => b.id === d.bin_id)?.name || '—'}</td><td><span className={'tag ' + (d.online ? 'b' : 'g')}>{d.online ? 'online' : 'offline'}</span></td><td>{d.last_seen || '—'}</td>
          <td><code style={{ fontSize: 11 }}>{show[d.id] ? d.api_key : '••••••••' + d.api_key.slice(-4)}</code> <a href="#" onClick={e => { e.preventDefault(); setShow({ ...show, [d.id]: !show[d.id] }) }}>{show[d.id] ? 'hide' : 'show'}</a></td>
          <td style={{ whiteSpace: 'nowrap' }}><button className="btn ghost" onClick={() => run(() => send(`/iot/devices/${d.id}/command`, 'POST', { command: 'servo', payload: { angle: +(prompt('Servo angle 0-180', '90') || 90) } }))}>Test servo</button>{' '}
            <button className="btn ghost" onClick={() => confirm('Rotate key? The device must be re-flashed.') && run(() => send(`/iot/devices/${d.id}/rotate-key`, 'POST'))}>Rotate key</button>{' '}
            <button className="btn ghost" onClick={() => confirm('Delete device?') && run(() => api('/iot/devices/' + d.id, { method: 'DELETE' }))}>✕</button></td></tr>)}</tbody></table></div>
    <div className="grid g2" style={{ marginTop: 16 }}>
      <div className="card"><h3 style={{ marginTop: 0 }}>Servo routing</h3><p className="sub">Angle (0–180°) sent to the sorter servo for each result. Unknown / low-confidence items use the reject route.</p>
        {map && Object.entries(map).map(([k, v]) => <div className="row" key={k} style={{ marginBottom: 6 }}><span style={{ width: 200 }}>{k}</span><input type="number" style={{ width: 80 }} min="0" max="180" value={v.angle} onChange={e => setMap({ ...map, [k]: { ...v, angle: +e.target.value } })} /><span className="sub">° channel</span><input type="number" style={{ width: 60 }} value={v.channel ?? 0} onChange={e => setMap({ ...map, [k]: { ...v, channel: +e.target.value } })} /></div>)}
        <button className="btn" onClick={() => run(() => send('/iot/servo-map', 'PUT', map))}>Save routing</button></div>
      <div className="card"><h3 style={{ marginTop: 0 }}>Device API (header <code>X-Device-Key</code>)</h3><pre style={{ fontSize: 11, whiteSpace: 'pre-wrap' }}>{`POST ${origin}/api/iot/device/classify   (multipart "file"=JPEG)
  -> {stop, reason, command:{command:"servo",payload:{angle,channel,route}}}
POST ${origin}/api/iot/device/telemetry  {"fill_pct":40,"weight_kg":12.5}
GET  ${origin}/api/iot/device/commands   -> pending commands + safety_stop
POST ${origin}/api/iot/device/commands/{id}/ack`}</pre></div></div>
    <div className="grid g2" style={{ marginTop: 16 }}>
      <div className="card"><h3 style={{ marginTop: 0 }}>Recent commands</h3><table><thead><tr><th>Time</th><th>Dev</th><th>Command</th><th>Status</th></tr></thead><tbody>{s.commands.slice(0, 12).map(c => <tr key={c.id}><td>{c.created}</td><td>{c.device_id}</td><td>{c.command} {c.payload?.angle != null ? c.payload.angle + '°' : ''}</td><td><span className={'tag ' + (c.status === 'blocked' ? 'r' : c.status === 'acked' ? 'b' : 'g')}>{c.status}</span></td></tr>)}</tbody></table></div>
      <div className="card"><h3 style={{ marginTop: 0 }}>Sensor readings</h3><table><thead><tr><th>Time</th><th>Dev</th><th>Fill %</th><th>kg</th></tr></thead><tbody>{s.readings.slice(0, 12).map((r, i) => <tr key={i}><td>{r.t}</td><td>{r.device_id}</td><td>{r.fill_pct ?? '—'}</td><td>{r.weight_kg ?? '—'}</td></tr>)}</tbody></table></div></div>
  </>)
}
