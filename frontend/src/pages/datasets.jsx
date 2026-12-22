import React, { useEffect, useRef, useState } from 'react'
import { api, send, T, usePoll, Bar, Msg, Stat } from '../api.jsx'

export function DatasetsPage() {
  const [list, setList] = useState([]), [sel, setSel] = useState(null), [name, setName] = useState(''), [slug, setSlug] = useState(''), [err, setErr] = useState(''), [job, setJob] = useState(null)
  const load = () => api('/datasets').then(l => { setList(l); if (sel) setSel(l.find(d => d.id === sel.id) || null) })
  useEffect(() => { load() }, [])
  usePoll(async () => { if (job) { const j = await api('/datasets/jobs/' + job); setJob(j.status === 'running' || j.status === 'queued' ? job : null); setProg(j); if (j.status !== 'running') load() } }, 2000, [job])
  const [prog, setProg] = useState(null)
  const create = async () => { if (!name.trim()) return; setErr(''); try { const d = await send('/datasets', 'POST', { name }); setName(''); await load(); setSel(d) } catch (e) { setErr(e.message) } }
  const kaggle = async () => { setErr(''); try { const r = await send('/datasets/kaggle', 'POST', { slug }); setJob(r.job_id); setSlug(''); load() } catch (e) { setErr(e.message) } }
  return (<>
    <h1>Datasets</h1><p className="sub">Build image datasets for training: download from Kaggle, upload photos/zip files, label, remove duplicates, split train/validation.</p>
    <div className="card row"><input style={{ maxWidth: 240 }} placeholder="New dataset name" value={name} onChange={e => setName(e.target.value)} /><button className="btn" onClick={create}>Create</button>
      <span style={{ width: 24 }} /><input style={{ maxWidth: 300 }} placeholder="Kaggle slug e.g. mostafaabla/garbage-classification" value={slug} onChange={e => setSlug(e.target.value)} /><button className="btn ghost" onClick={kaggle}>Download from Kaggle</button></div>
    <Msg e={err} />
    {prog && <div className="card" style={{ marginTop: 12 }}>Kaggle job #{prog.id}: <b>{prog.status}</b> {prog.message} <Bar value={prog.progress} /></div>}
    <div className="grid g21" style={{ marginTop: 16 }}>
      <div className="card"><table><thead><tr><th>Name</th><th>Images</th><th>Classes</th><th>Split</th><th>Status</th></tr></thead><tbody>
        {list.map(d => <tr key={d.id} onClick={() => setSel(d)} style={{ cursor: 'pointer', background: sel?.id === d.id ? '#e7f6ec' : '' }}><td>{d.name}{d.readonly && <span className="tag g" style={{ marginLeft: 6 }}>read-only</span>}</td><td>{d.total}</td><td>{Object.keys(d.classes).length}</td>
          <td>{d.split.train != null ? `${d.split.train} / ${d.split.val}` : '—'}</td><td>{d.status}</td></tr>)}</tbody></table>
        {!list.length && <p className="sub">No datasets yet.</p>}</div>
      {sel && <Detail key={sel.id} d={sel} reload={load} onDelete={() => { setSel(null); load() }} />}
    </div></>)
}

function Detail({ d, reload, onDelete }) {
  const [label, setLabel] = useState(''), [busy, setBusy] = useState(false), [msg, setMsg] = useState(''), [ratio, setRatio] = useState(0.15), [cls, setCls] = useState(Object.keys(d.classes)[0] || ''), [imgs, setImgs] = useState(null), [pick, setPick] = useState([]), [to, setTo] = useState(''), ref = useRef()
  useEffect(() => { if (cls && d.classes[cls] != null) api(`/datasets/${d.id}/images?cls=${encodeURIComponent(cls)}`).then(setImgs).catch(() => setImgs(null)); setPick([]) }, [cls, d.total])
  const run = async f => { setBusy(true); setMsg(''); try { await f() } catch (e) { setMsg(e.message) } setBusy(false); reload() }
  const upload = files => run(async () => { const fd = new FormData(); fd.append('label', label || 'unlabeled'); [...files].forEach(f => fd.append('files', f)); const r = await api(`/datasets/${d.id}/upload`, { method: 'POST', body: fd }); setMsg(`Saved ${r.saved}, rejected ${r.rejected}`) })
  const act = (path, body, text) => run(async () => { const r = await send(`/datasets/${d.id}/${path}`, 'POST', body); setMsg(text ? text(r) : 'Done') })
  const classes = Object.entries(d.classes)
  return (<div className="card"><div className="row" style={{ justifyContent: 'space-between' }}><h3 style={{ margin: 0 }}>{d.name}</h3>
    <button className="btn ghost" onClick={async () => { if (confirm('Delete dataset' + (d.readonly ? ' entry (files are kept)' : ' and all its images') + '?')) { await api('/datasets/' + d.id, { method: 'DELETE' }); onDelete() } }}>Delete</button></div>
    <div className="grid g3" style={{ margin: '10px 0' }}><Stat label="Images" value={d.total} /><Stat label="Train" value={d.split.train ?? '—'} /><Stat label="Val" value={d.split.val ?? '—'} /></div>
    {classes.map(([c, n]) => <div key={c} style={{ cursor: 'pointer' }} onClick={() => setCls(c)}><b style={{ color: c === cls ? '#0f7a37' : '' }}>{c}</b> · {n}<Bar value={n} max={Math.max(...classes.map(x => x[1]))} /></div>)}
    {!d.readonly && <>
      <h4>Upload images / zip</h4><div className="row"><input style={{ maxWidth: 150 }} placeholder="class label" value={label} onChange={e => setLabel(e.target.value)} />
        <input ref={ref} type="file" multiple accept="image/*,.zip" hidden onChange={e => { upload(e.target.files); e.target.value = '' }} /><button className="btn" disabled={busy || !label} onClick={() => ref.current.click()}>Choose files</button></div>
      <p className="sub">Zip: sub-folder names become class labels (folder-less files use the label above).</p>
      <h4>Prepare</h4><div className="row"><button className="btn ghost" disabled={busy} onClick={() => act('duplicates/remove', null, r => `Removed ${r.removed} duplicate(s)`)}>Remove duplicates</button>
        <span className="sub">Val ratio</span><input type="number" style={{ width: 80 }} step="0.05" value={ratio} onChange={e => setRatio(+e.target.value)} />
        <button className="btn" disabled={busy} onClick={() => act('split', { val_ratio: ratio }, () => 'Split created')}>Split train / val</button></div></>}
    {msg && <p className="sub">{msg}</p>}
    {cls && imgs && <><h4>Label / review: {cls} ({imgs.total})</h4>
      <div className="thumbs">{imgs.files.map(f => <img key={f} loading="lazy" className={pick.includes(f) ? 'sel' : ''} src={`/api/datasets/${d.id}/image${'?cls=' + encodeURIComponent(cls) + '&name=' + f + '&token=' + sessionStorage.getItem('token')}`} onClick={() => setPick(p => p.includes(f) ? p.filter(x => x !== f) : [...p, f])} />)}</div>
      {!d.readonly && pick.length > 0 && <div className="row" style={{ marginTop: 8 }}>{pick.length} selected → <input style={{ maxWidth: 140 }} placeholder="move to class" value={to} onChange={e => setTo(e.target.value)} />
        <button className="btn" disabled={!to} onClick={() => act('relabel', { cls, files: pick, to }, r => `Moved ${r.changed}`)}>Relabel</button>
        <button className="btn red" onClick={() => confirm('Delete selected images?') && act('relabel', { cls, files: pick, to: null }, r => `Deleted ${r.changed}`)}>Delete</button></div>}</>}
  </div>)
}
