import React, { useEffect, useState } from 'react'
import { api, send, T, usePoll, Bar, Msg, LineChart } from '../api.jsx'

export function TrainingPage() {
  const [ds, setDs] = useState([]), [jobs, setJobs] = useState([]), [sel, setSel] = useState(null), [det, setDet] = useState(null)
  const [f, setF] = useState({ kind: 'cls', dataset_id: '', data_yaml: '', epochs: 10, imgsz: 224, batch: 16 }), [err, setErr] = useState('')
  useEffect(() => { api('/datasets').then(l => { setDs(l); const r = l.find(d => d.split.train); if (r) setF(x => ({ ...x, dataset_id: r.id })) }) }, [])
  usePoll(async () => { const l = await api('/training/jobs'); setJobs(l); if (sel) setDet(await api('/training/jobs/' + sel)) }, 2500, [sel])
  const start = async () => {
    setErr('')
    try { const b = { ...f, dataset_id: f.kind === 'cls' ? +f.dataset_id : null, data_yaml: f.kind === 'det' ? f.data_yaml : null }; const j = await send('/training/start', 'POST', b); setSel(j.id) } catch (e) { setErr(e.message) }
  }
  const active = jobs.find(j => j.status === 'running')
  const set = k => e => setF({ ...f, [k]: e.target.value })
  return (<>
    <h1>Model Training</h1><p className="sub">Starts <code>training/train.py</code> as a background job. One job at a time; progress comes from the run's results.csv. Finished models are registered under Model Management (not activated automatically).</p>
    <div className="card"><div className="row">
      <select value={f.kind} onChange={set('kind')}><option value="cls">Classifier (YOLO-cls)</option><option value="det">Detector (YOLO boxes)</option></select>
      {f.kind === 'cls' ? <select value={f.dataset_id} onChange={set('dataset_id')}><option value="">— dataset with a split —</option>{ds.filter(d => d.split.train).map(d => <option key={d.id} value={d.id}>{d.name} ({d.split.train}/{d.split.val})</option>)}</select>
        : <input style={{ maxWidth: 280 }} placeholder="data.yaml path relative to data/ folder" value={f.data_yaml} onChange={set('data_yaml')} />}
      <label className="sub">Epochs</label><input type="number" style={{ width: 80 }} value={f.epochs} onChange={e => setF({ ...f, epochs: +e.target.value })} />
      <label className="sub">Img</label><input type="number" style={{ width: 80 }} value={f.imgsz} onChange={e => setF({ ...f, imgsz: +e.target.value })} />
      <label className="sub">Batch</label><input type="number" style={{ width: 70 }} value={f.batch} onChange={e => setF({ ...f, batch: +e.target.value })} />
      <button className="btn" disabled={!!active} onClick={start}>{active ? 'A job is running…' : 'Start training'}</button></div>
      <p className="sub" style={{ margin: '8px 0 0' }}>Training uses a lot of RAM/CPU. Low epochs/batch recommended on small laptops.</p><Msg e={err} /></div>
    <div className="grid g21" style={{ marginTop: 16 }}>
      <div className="card"><h3 style={{ marginTop: 0 }}>Jobs</h3><table><thead><tr><th>#</th><th>Type</th><th>Status</th><th>Progress</th><th>Started</th></tr></thead><tbody>
        {jobs.map(j => <tr key={j.id} style={{ cursor: 'pointer', background: sel === j.id ? '#e7f6ec' : '' }} onClick={() => setSel(j.id)}><td>{j.id}</td><td>{j.kind.replace('train_', '')}</td>
          <td><span className={'tag ' + (j.status === 'done' ? 'b' : j.status === 'failed' ? 'r' : j.status === 'running' ? 'w' : 'g')}>{j.status}</span></td><td style={{ minWidth: 100 }}>{Math.round(j.progress)}%<Bar value={j.progress} /></td><td>{j.started || '—'}</td></tr>)}</tbody></table>
        {!jobs.length && <p className="sub">No training jobs yet.</p>}</div>
      {det && <Job j={det} />}
    </div></>)
}

function Job({ j }) {
  const s = j.series
  return (<div className="card"><div className="row" style={{ justifyContent: 'space-between' }}><h3 style={{ margin: 0 }}>Job #{j.id}</h3>
    {j.status === 'running' && <button className="btn red" onClick={() => confirm('Stop this training job?') && send(`/training/jobs/${j.id}/cancel`, 'POST')}>Stop</button>}</div>
    <p>{j.status} · {j.message}</p><Bar value={j.progress} />
    <h4>Loss</h4><LineChart labels={s.epoch} series={[{ name: 'train', color: '#ea7c1c', data: s.train_loss }, { name: 'val', color: '#2563eb', data: s.val_loss }]} />
    <h4>{s.metric_name === 'accuracy' ? 'Accuracy (top-1)' : 'mAP50-95'}</h4><LineChart labels={s.epoch} series={[{ name: s.metric_name, color: '#16a34a', data: s.accuracy }]} />
    {j.images.includes('confusion_matrix.png') && <><h4>Confusion matrix</h4><img className="media" src={`/api/training/jobs/${j.id}/image/confusion_matrix.png${T()}`} /></>}
    {j.result?.metrics && <p className="sub">Registered as model version #{j.result.model_version_id} — activate it in Model Management.</p>}
    <details><summary className="sub">Log</summary><pre style={{ fontSize: 11, maxHeight: 200, overflow: 'auto' }}>{j.log.join('\n')}</pre></details></div>)
}
