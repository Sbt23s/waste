import React, { useEffect, useState } from 'react'
import { api, qs, download, can, Tag, Bar, Stat, LineChart } from '../api.jsx'

export function HistoryPage({ me }) {
  const [f, setF] = useState({ date_from: '', date_to: '', location: '', user_id: '', source: '', group: '', material: '', q: '' }), [opts, setOpts] = useState({ locations: [], sources: [], users: [], materials: [] })
  const [d, setD] = useState(null), [sum, setSum] = useState(null), [page, setPage] = useState(1), [err, setErr] = useState('')
  useEffect(() => { api('/history/filters').then(setOpts) }, [])
  const load = async (p = page) => { setErr(''); try { setD(await api('/history' + qs({ ...f, page: p, size: 25 }))); setSum(await api('/history/summary' + qs(f))) } catch (e) { setErr(e.message) } }
  useEffect(() => { load(page) }, [page])
  const set = k => e => setF({ ...f, [k]: e.target.value })
  const apply = () => { setPage(1); load(1) }
  const pages = d ? Math.max(1, Math.ceil(d.total / d.size)) : 1
  const days = sum?.by_day || []
  return (<>
    <h1>History & Reports</h1><p className="sub">Every stored detection, filterable by date, user and location. Export the current filter as CSV, Excel or PDF.</p>
    <div className="card"><div className="row">
      <input type="date" style={{ width: 150 }} value={f.date_from} onChange={set('date_from')} /><span className="sub">to</span><input type="date" style={{ width: 150 }} value={f.date_to} onChange={set('date_to')} />
      <select value={f.location} onChange={set('location')}><option value="">All locations</option>{opts.locations.map(l => <option key={l}>{l}</option>)}</select>
      <select value={f.user_id} onChange={set('user_id')}><option value="">All users</option>{opts.users.map(u => <option key={u.id} value={u.id}>{u.name}</option>)}</select>
      <select value={f.source} onChange={set('source')}><option value="">All sources</option>{opts.sources.map(l => <option key={l}>{l}</option>)}</select>
      <select value={f.material} onChange={set('material')}><option value="">All materials</option>{opts.materials.map(l => <option key={l}>{l}</option>)}</select>
      <input style={{ width: 140 }} placeholder="object contains…" value={f.q} onChange={set('q')} />
      <button className="btn" onClick={apply}>Apply</button>
      {can(me, 'reports.export') && <>{['csv', 'xlsx', 'pdf'].map(x => <button key={x} className="btn ghost" onClick={() => download('/reports/export', { ...f, format: x })}>⬇ {x.toUpperCase()}</button>)}
        <button className="btn ghost" onClick={() => download('/reports/export', { ...f, format: 'pdf', report: 'summary' })}>⬇ Summary PDF</button></>}</div>
      {err && <p style={{ color: '#dc2626' }}>{err}</p>}</div>
    {sum && <div className="grid g4" style={{ marginTop: 16 }}><Stat label="Matching detections" value={sum.total} /><Stat label="Avg confidence" value={sum.avg_confidence} /><Stat label="Unknown items" value={sum.unknown} /><Stat label="Locations" value={Object.keys(sum.by_location).length} /></div>}
    {sum && <div className="grid g2" style={{ marginTop: 16 }}>
      <div className="card"><h3 style={{ marginTop: 0 }}>Per day</h3><LineChart labels={days.map(x => x[0].slice(5))} series={[{ name: 'detections', color: '#16a34a', data: days.map(x => x[1]) }]} fmt={v => Math.round(v)} /></div>
      <div className="card"><h3 style={{ marginTop: 0 }}>Breakdown</h3>{[['By group', sum.by_group], ['By location', sum.by_location], ['By user', sum.by_user]].map(([t, o]) => <div key={t}><b>{t}</b>
        {Object.entries(o).map(([k, n]) => <div key={k}>{k} · {n}<Bar value={n} max={sum.total} /></div>)}</div>)}</div></div>}
    {d && <div className="card" style={{ marginTop: 16 }}><table><thead><tr><th>Time</th><th>Source</th><th>Object</th><th>Group</th><th>Material</th><th>Conf.</th><th>Location</th><th>User</th><th>Recyclable</th></tr></thead><tbody>
      {d.rows.map(r => <tr key={r.id}><td>{r.created}</td><td>{r.source}</td><td>{r.label}{r.unknown && <span className="tag w" style={{ marginLeft: 4 }}>?</span>}</td><td><Tag g={r.grp} /></td><td>{r.material}</td><td>{Math.round(r.confidence * 100)}%</td><td>{r.location}</td><td>{r.user}</td><td>{r.recyclable == null ? '—' : r.recyclable ? '♻' : 'no'}</td></tr>)}</tbody></table>
      <div className="row" style={{ marginTop: 10 }}><button className="btn ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>‹ Prev</button><span>Page {page} / {pages} · {d.total} rows</span><button className="btn ghost" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next ›</button></div></div>}
  </>)
}
