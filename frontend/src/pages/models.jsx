import React, { useState } from 'react'
import { api, send, usePoll, Msg } from '../api.jsx'

export function ModelsPage() {
  const [d, setD] = useState(null), [logs, setLogs] = useState(null), [err, setErr] = useState('')
  const load = async () => { setD(await api('/models')); setLogs(await api('/models/logs/summary')) }
  usePoll(load, 10000)
  const act = async (f) => { setErr(''); try { setD(await f()) } catch (e) { setErr(e.message) } }
  if (!d) return <p>Loading…</p>
  return (<>
    <h1>Model Management</h1><p className="sub">Runtime: detector <b>{d.runtime.detector}</b> · classifier <b>{d.runtime.classifier}</b>. Activating a version swaps the live model without a restart; the previous live file is kept so you can roll back.</p>
    <div className="row" style={{ marginBottom: 12 }}><button className="btn ghost" onClick={() => act(() => api('/models/scan', { method: 'POST' }).then(() => api('/models')))}>Scan models/ folder</button>
      <button className="btn ghost" onClick={() => act(() => send('/models/rollback/cls', 'POST'))}>Rollback classifier</button>
      <button className="btn ghost" onClick={() => act(() => send('/models/rollback/det', 'POST'))}>Rollback detector</button></div><Msg e={err} />
    <div className="card"><table><thead><tr><th>#</th><th>Name</th><th>Type</th><th>Metrics</th><th>Size</th><th>Created</th><th>Notes</th><th /></tr></thead><tbody>
      {d.versions.map(v => <tr key={v.id}><td>{v.id}</td><td>{v.name} {v.active && <span className="tag b">ACTIVE</span>}{!v.exists && <span className="tag r">file missing</span>}</td><td>{v.kind}</td>
        <td style={{ fontSize: 12 }}>{v.metrics ? Object.entries(v.metrics).filter(([k, x]) => typeof x === 'number').map(([k, x]) => `${k}: ${x}`).join(' · ') : '—'}</td>
        <td>{v.size_mb ?? '—'} MB</td><td>{v.created}</td>
        <td><input defaultValue={v.notes || ''} style={{ minWidth: 120 }} onBlur={e => e.target.value !== (v.notes || '') && send('/models/' + v.id, 'PATCH', { notes: e.target.value })} /></td>
        <td style={{ whiteSpace: 'nowrap' }}>{!v.active && <button className="btn ghost" disabled={!v.exists} onClick={() => confirm(`Activate ${v.name}?`) && act(() => send(`/models/${v.id}/activate`, 'POST'))}>Activate</button>}{' '}
          {!v.active && <button className="btn ghost" onClick={() => confirm('Delete this version?') && act(() => api('/models/' + v.id, { method: 'DELETE' }))}>✕</button>}</td></tr>)}</tbody></table>
      {!d.versions.length && <p className="sub">No model files yet. Train one, or put .pt files into the models/ folder and press Scan.</p>}</div>
    {logs && <div className="grid g2" style={{ marginTop: 16 }}>
      <div className="card"><h3 style={{ marginTop: 0 }}>Inference (last 7 days)</h3><table><thead><tr><th>Model</th><th>Calls</th><th>Avg ms</th><th>Avg objects</th></tr></thead><tbody>
        {logs.by_model.map(m => <tr key={m.model}><td>{m.model}</td><td>{m.count}</td><td>{m.avg_latency_ms}</td><td>{m.avg_detections}</td></tr>)}</tbody></table></div>
      <div className="card"><h3 style={{ marginTop: 0 }}>Recent inference log</h3><table><thead><tr><th>Time</th><th>Source</th><th>Model</th><th>n</th><th>ms</th></tr></thead><tbody>
        {logs.recent.slice(0, 10).map((r, i) => <tr key={i}><td>{r.t}</td><td>{r.source}</td><td>{r.model}</td><td>{r.n}</td><td>{r.latency_ms}</td></tr>)}</tbody></table></div></div>}
  </>)
}
