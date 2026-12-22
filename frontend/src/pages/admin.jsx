import React, { useEffect, useState } from 'react'
import { api, send, qs, download, usePoll, Bar, Stat, Msg } from '../api.jsx'

const dur = s => `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`

export function SystemPage() {
  const [h, setH] = useState(null), [bk, setBk] = useState([]), [inc, setInc] = useState(false), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  const load = async () => { setH(await api('/admin/health')); setBk(await api('/admin/backups')) }
  usePoll(load, 5000)
  const backup = async () => { setBusy(true); setErr(''); try { await send('/admin/backup?include_models=' + inc, 'POST'); await load() } catch (e) { setErr(e.message) } setBusy(false) }
  if (!h) return <p>Loading…</p>
  const warn = (h.disk.used_pct > 90 || h.memory?.used_pct > 90)
  return (<>
    <h1>System Health & Backup</h1><p className="sub">Status <b style={{ color: h.status === 'ok' ? '#16a34a' : '#dc2626' }}>{h.status}</b> · uptime {dur(h.uptime_s)} · Python {h.python} · {h.platform}</p>
    {warn && <div className="card" style={{ borderColor: '#ea7c1c', marginBottom: 12 }}>⚠ Disk or memory is almost full — free some space before training or backing up.</div>}
    <div className="grid g4"><Stat label={`Database (${h.database.dialect})`} value={h.database.ok ? h.database.latency_ms + ' ms' : 'DOWN'} cls={h.database.ok ? '' : 'dry'} />
      <Stat label="Disk used" value={h.disk.used_pct + '%'} /><Stat label="RAM used" value={h.memory ? h.memory.used_pct + '%' : '—'} /><Stat label="CPU" value={h.cpu_pct != null ? h.cpu_pct + '%' : '—'} /></div>
    <div className="grid g2" style={{ marginTop: 16 }}>
      <div className="card"><h3 style={{ marginTop: 0 }}>Resources</h3>
        <div>Disk: {h.disk.free_gb} GB free of {h.disk.total_gb} GB</div><Bar value={h.disk.used_pct} color={h.disk.used_pct > 90 ? '#dc2626' : '#16a34a'} />
        {h.memory && <><div>RAM: {h.memory.available_gb} GB free of {h.memory.total_gb} GB (server uses {h.process_mem_mb} MB)</div><Bar value={h.memory.used_pct} color={h.memory.used_pct > 90 ? '#dc2626' : '#16a34a'} /></>}
        <div>Folders: {Object.entries(h.folders_mb).map(([k, v]) => `${k} ${v ?? '>20k files'} MB`).join(' · ')}</div>
        <div>Detector: {h.detector.detector} · classifier {h.detector.classifier} · {h.detector.loaded ? 'loaded' : 'idle (loads on first use)'}</div><div>Running jobs: {h.running_jobs}</div></div>
      <div className="card"><h3 style={{ marginTop: 0 }}>Table rows</h3><div style={{ columns: 2, fontSize: 13 }}>{Object.entries(h.table_rows).map(([k, v]) => <div key={k}>{k}: <b>{v}</b></div>)}</div></div></div>
    <div className="card" style={{ marginTop: 16 }}><div className="row" style={{ justifyContent: 'space-between' }}><h3 style={{ margin: 0 }}>Backups</h3>
      <div className="row"><label><input type="checkbox" style={{ width: 'auto' }} checked={inc} onChange={e => setInc(e.target.checked)} /> include model files</label><button className="btn" disabled={busy} onClick={backup}>{busy ? 'Working…' : 'Create backup now'}</button></div></div>
      <p className="sub">Zip with every database table as JSON (portable between SQLite and MySQL). Stored in data/backups (newest 10 kept). Restore with <code>python backend/restore_backup.py &lt;file&gt;</code> while the server is stopped.</p><Msg e={err} />
      <table><thead><tr><th>File</th><th>Size</th><th>Created</th><th /></tr></thead><tbody>{bk.map(b => <tr key={b.name}><td>{b.name}</td><td>{b.size_mb} MB</td><td>{b.created}</td>
        <td><button className="btn ghost" onClick={() => download('/admin/backups/' + b.name)}>⬇ Download</button> <button className="btn ghost" onClick={async () => { if (confirm('Delete backup?')) setBk(await api('/admin/backups/' + b.name, { method: 'DELETE' })) }}>✕</button></td></tr>)}</tbody></table></div>
  </>)
}

export function AuditPage() {
  const [f, setF] = useState({ action: '', user: '', date_from: '', date_to: '', q: '' }), [d, setD] = useState(null), [page, setPage] = useState(1), [err, setErr] = useState('')
  const load = async (p = page) => { setErr(''); try { setD(await api('/admin/audit' + qs({ ...f, page: p, size: 50 }))) } catch (e) { setErr(e.message) } }
  useEffect(() => { load(page) }, [page])
  const set = k => e => setF({ ...f, [k]: e.target.value })
  const pages = d ? Math.max(1, Math.ceil(d.total / 50)) : 1
  return (<>
    <h1>Audit Log</h1><p className="sub">Who did what: logins, user/role changes, settings, datasets, training, models, exports, IoT commands, backups.</p>
    <div className="card row"><select value={f.action} onChange={set('action')}><option value="">All actions</option>{(d?.actions || []).map(a => <option key={a}>{a}</option>)}</select>
      <input style={{ width: 150 }} placeholder="user email" value={f.user} onChange={set('user')} /><input type="date" style={{ width: 150 }} value={f.date_from} onChange={set('date_from')} /><input type="date" style={{ width: 150 }} value={f.date_to} onChange={set('date_to')} />
      <input style={{ width: 160 }} placeholder="detail contains…" value={f.q} onChange={set('q')} /><button className="btn" onClick={() => { setPage(1); load(1) }}>Apply</button>
      <button className="btn ghost" onClick={() => download('/admin/audit/export', f)}>⬇ CSV</button></div><Msg e={err} />
    {d && <div className="card" style={{ marginTop: 16 }}><table><thead><tr><th>Time</th><th>User</th><th>Action</th><th>Target</th><th>Detail</th><th>IP</th></tr></thead><tbody>
      {d.rows.map(r => <tr key={r.id}><td>{r.t}</td><td>{r.user}</td><td><b>{r.action}</b></td><td>{r.target}</td><td style={{ maxWidth: 360, fontSize: 12, wordBreak: 'break-word' }}>{r.detail}</td><td>{r.ip}</td></tr>)}</tbody></table>
      <div className="row" style={{ marginTop: 10 }}><button className="btn ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>‹ Prev</button><span>Page {page} / {pages} · {d.total} entries</span><button className="btn ghost" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next ›</button></div></div>}
  </>)
}
