import React, { useEffect, useRef, useState } from 'react'

import { api, T, JSONH, BIO, col, Tag } from './api.jsx'
import { SettingsPage } from './pages/settings.jsx'
import { DatasetsPage } from './pages/datasets.jsx'
import { TrainingPage } from './pages/training.jsx'
import { ModelsPage } from './pages/models.jsx'
import { TrackingPage } from './pages/tracking.jsx'
import { ChatPage } from './pages/chat.jsx'
import { HistoryPage } from './pages/history.jsx'
import { AuditPage } from './pages/admin.jsx'
import { ImagePage, Webcam } from './pages/scan.jsx'
import { AccountPage } from './pages/account.jsx'

function Summary({ s }) {
  if (!s) return null
  return (
    <div className="row" style={{ marginTop: 10 }}>
      <b>{s.total} item(s)</b>
      {Object.entries(s.groups).map(([g, n]) => <span key={g}><Tag g={g} /> ×{n}</span>)}
      {Object.entries(s.materials).map(([m, n]) => <span key={m} className="tag" style={{ background: '#eef2f0' }}>{m} ×{n}</span>)}
    </div>
  )
}

function Table({ dets }) {
  if (!dets?.length) return <p className="sub">No waste detected.</p>
  return (
    <table><thead><tr><th>Object</th><th>Material / type</th><th>Group</th><th>Conf.</th><th>Size</th><th>Condition</th><th>Contam.</th><th>Recyclable</th><th>Quality</th><th>How to dispose</th></tr></thead>
      <tbody>{dets.map((d, i) => <tr key={i} style={d.unknown ? { background: '#fffbe6' } : null}><td>{d.label}{d.unknown && <span className="tag w" style={{ marginLeft: 4 }}>unknown</span>}</td>
        <td>{d.material}{(d.plastic_type || d.paper_type) && <div className="sub" style={{ margin: 0 }}>{d.plastic_type || d.paper_type}</div>}</td><td><Tag g={d.group} /></td>
        <td>{Math.round(d.confidence * 100)}%</td><td>{d.size}</td><td>{d.condition}</td><td>{d.contamination}</td>
        <td>{d.recyclable ? '♻ yes' : 'no'}{d.hazardous && <span className="tag r" style={{ marginLeft: 4 }}>hazardous</span>}</td><td>{d.quality}</td><td>{d.tip}</td></tr>)}</tbody></table>
  )
}

function Dashboard({ me }) {
  const [s, setS] = useState(null), [info, setInfo] = useState({})
  useEffect(() => { api('/info').then(setInfo); const f = () => api('/stats').then(setS); f(); const t = setInterval(f, 2000); return () => clearInterval(t) }, [])
  if (!s) return <p>Loading…</p>
  const bio = s.groups[BIO] || 0, dry = s.total - bio, pct = v => (s.total ? (v / s.total) * 100 : 0)
  return (<>
    <h1>Dashboard</h1><p className="sub">Live waste analytics · Detector: {info.detector} · Classifier: {info.classifier}</p>
    <div className="grid g4">
      <div className="card stat"><span>Total detected</span><b>{s.total}</b></div>
      <div className="card stat"><span>Biodegradable</span><b className="bio">{bio}</b></div>
      <div className="card stat"><span>Non-Biodegradable (Dry)</span><b className="dry">{dry}</b></div>
      <div className="card stat"><span>Metal items</span><b>{s.materials.metal || 0}</b></div>
    </div>
    <div className="grid g21" style={{ marginTop: 16 }}>
      <div className="card"><h3 style={{ marginTop: 0 }}>Recent detections</h3>
        <table><thead><tr><th>Time</th><th>Source</th><th>Object</th><th>Type</th><th>Conf.</th></tr></thead>
          <tbody>{s.events.map((e, i) => <tr key={i}><td>{e.t}</td><td>{e.source}</td><td>{e.label}</td><td><Tag g={e.group} /></td><td>{Math.round(e.confidence * 100)}%</td></tr>)}</tbody></table></div>
      <div className="card"><h3 style={{ marginTop: 0 }}>Distribution</h3>
        <div>Biodegradable · {bio}</div><div className="bar"><i style={{ width: pct(bio) + '%', background: '#16a34a' }} /></div>
        <div>Dry / Non-bio · {dry}</div><div className="bar"><i style={{ width: pct(dry) + '%', background: '#ea7c1c' }} /></div>
        <h4>By material</h4>
        {Object.entries(s.materials).map(([m, n]) => <div key={m}>{m} · {n}<div className="bar"><i style={{ width: pct(n) + '%', background: '#0f7a37' }} /></div></div>)}
        {me.permissions.includes('stats.reset') && <button className="btn ghost" onClick={() => api('/stats/reset', { method: 'POST' }).then(setS)}>Reset stats</button>}</div>
    </div></>)
}

function VideoPage() {
  const [id, setId] = useState(null), [st, setSt] = useState(null), [busy, setBusy] = useState(false), ref = useRef()
  useEffect(() => { if (!id) return; const t = setInterval(() => api(`/video/${id}/status`).then(setSt).catch(() => {}), 1000); return () => clearInterval(t) }, [id])
  const go = async f => { if (!f) return; setBusy(true); setSt(null); const fd = new FormData(); fd.append('file', f); try { const r = await api('/video', { method: 'POST', body: fd }); setId(r.id) } catch (e) { alert(e.message) } setBusy(false) }
  return (<>
    <h1>Video Detection</h1><p className="sub">Upload a video; it is analysed frame by frame and streamed back annotated.</p>
    <input ref={ref} type="file" accept="video/*" hidden onChange={e => go(e.target.files[0])} />
    <div className="drop" onClick={() => ref.current.click()}>{busy ? 'Uploading…' : 'Click to choose a video'}</div>
    {id && <div className="grid g21" style={{ marginTop: 16 }}>
      <div className="card"><img key={id} className="media" src={`/api/video/${id}/stream${T()}`} /></div>
      <div className="card"><h3 style={{ marginTop: 0 }}>Progress {st?.progress ?? 0}% {st?.done && '✓'}</h3>
        <div className="bar"><i style={{ width: (st?.progress || 0) + '%', background: '#16a34a' }} /></div>
        <Summary s={st?.summary} /><p className="sub">Counts are the peak number of items seen at once.</p></div></div>}
  </>)
}

function Cameras({ me }) {
  const [L, setL] = useState([]), [n, setN] = useState(''), [u, setU] = useState('')
  const can = me.permissions.includes('camera.manage')
  useEffect(() => { api('/cameras').then(setL) }, [])
  const add = async () => { if (!n || !u) return; setL(await api('/cameras', { method: 'POST', headers: JSONH, body: JSON.stringify({ name: n, url: u }) })); setN(''); setU('') }
  return (<>
    <h1>Camera Links</h1><p className="sub">Add CCTV / IP / RTSP / HTTP-MJPEG links (or a USB index like 0). Each stream is detected live on the server.</p>
    {can && <div className="card row"><div style={{ flex: 1, minWidth: 140 }}><input placeholder="Camera name" value={n} onChange={e => setN(e.target.value)} /></div>
      <div style={{ flex: 3, minWidth: 220 }}><input placeholder="rtsp://user:pass@192.168.1.10:554/stream  or  http://…/video  or  0" value={u} onChange={e => setU(e.target.value)} /></div>
      <button className="btn" onClick={add}>Add camera</button></div>}
    <div className="grid g2" style={{ marginTop: 16 }}>{L.map(c => <div className="card" key={c.id}>
      <div className="row" style={{ justifyContent: 'space-between' }}><b>{c.name}</b>{can && <button className="btn ghost" onClick={async () => setL(await api('/cameras/' + c.id, { method: 'DELETE' }))}>Remove</button>}</div>
      <img className="media" style={{ marginTop: 10, minHeight: 160 }} src={`/api/stream/${c.id}${T()}`} /></div>)}</div></>)
}

function Login({ onAuth }) {
  const rtok = new URLSearchParams(location.search).get('reset'), [mode, setMode] = useState(rtok ? 'reset' : 'login'), [info, setInfo] = useState(''), [f, setF] = useState({ name: '', email: '', password: '' }), [err, setErr] = useState(''), [busy, setBusy] = useState(false), [show, setShow] = useState(false)
  const [br, setBr] = useState({ app_name: 'Smart Waste AI', title: '', tagline: '', image_url: '/api/branding/image', allow_registration: true, demo_login: null })
  useEffect(() => { fetch('/api/branding').then(r => r.json()).then(setBr).catch(() => {}) }, [])
  const submit = async e => {
    e.preventDefault(); setErr(''); setInfo(''); setBusy(true)
    if (mode === 'forgot' || mode === 'reset') {
      try {
        if (mode === 'forgot') { await api('/auth/forgot', { method: 'POST', headers: JSONH, body: JSON.stringify({ email: f.email }) }); setInfo('If that e-mail is registered, a reset link is on its way. It is valid for 30 minutes.') }
        else { await api('/auth/reset', { method: 'POST', headers: JSONH, body: JSON.stringify({ token: rtok, password: f.password }) }); history.replaceState(null, '', '/'); setMode('login'); setF({ ...f, password: '' }); setInfo('Password changed. Sign in with your new password.') }
      } catch (x) { setErr(x.message) } finally { setBusy(false) }
      return
    }
    try { const r = await api('/auth/' + mode, { method: 'POST', headers: JSONH, body: JSON.stringify(f) }); sessionStorage.setItem('token', r.token); onAuth(r.user) }
    catch (x) { setErr(x.message) } finally { setBusy(false) }
  }
  const set = k => e => setF({ ...f, [k]: e.target.value })
  const login = mode === 'login', forgot = mode === 'forgot', reset = mode === 'reset'
  return (<div className="auth">
    <section className="auth-hero" style={{ backgroundImage: `url(${br.image_url})` }}>
      <div className="auth-shade">
        <div className="auth-brand">♻ {br.app_name}</div>
        <div><h2>{br.title}</h2><p>{br.tagline}</p>
          <div className="auth-chips"><span>AI detection</span><span>IoT auto-segregation</span><span>Live analytics</span></div></div>
      </div>
    </section>
    <section className="auth-side">
      <form className="auth-card" onSubmit={submit}>
        <div className="logo" style={{ padding: 0 }}>♻ {br.app_name}</div>
        <h1 style={{ margin: '18px 0 4px' }}>{login ? 'Welcome back' : forgot ? 'Forgot password' : reset ? 'Choose a new password' : 'Create your account'}</h1>
        <p className="sub" style={{ marginBottom: 20 }}>{login ? 'Sign in to continue to your dashboard.' : forgot ? 'Enter your account e-mail and we will send you a reset link.' : reset ? 'At least 8 characters with a letter and a number.' : 'Register to start using the system.'}</p>
        {mode === 'register' && <p><label className="sub">Full name</label><input autoComplete="name" placeholder="Your name" value={f.name} onChange={set('name')} required /></p>}
        {!reset && <p><label className="sub">Email</label><input type="email" autoComplete="username" placeholder="you@company.com" value={f.email} onChange={set('email')} required /></p>}
        {!forgot && <p><label className="sub">{reset ? 'New password' : 'Password'}</label>
          <span className="pw"><input type={show ? 'text' : 'password'} autoComplete={login ? 'current-password' : 'new-password'} placeholder="••••••••" value={f.password} onChange={set('password')} required />
            <button type="button" className="eye" onClick={() => setShow(!show)}>{show ? 'Hide' : 'Show'}</button></span></p>}
        {login && <p className="sub" style={{ textAlign: 'right', margin: '-6px 0 12px', cursor: 'pointer', color: '#16a34a' }} onClick={() => { setMode('forgot'); setErr(''); setInfo('') }}>Forgot password?</p>}
        {info && <p style={{ color: '#16a34a', fontSize: 13 }}>{info}</p>}
        {err && <p className="auth-err">{err}</p>}
        <button className="btn" style={{ width: '100%', padding: '12px 18px' }} disabled={busy}>{busy ? 'Please wait…' : login ? 'Sign in' : forgot ? 'Send reset link' : reset ? 'Change password' : 'Register'}</button>
        {(forgot || reset) && <p className="sub" style={{ textAlign: 'center', margin: '16px 0 0', cursor: 'pointer' }} onClick={() => { history.replaceState(null, '', '/'); setMode('login'); setErr(''); setInfo('') }}>Back to sign in</p>}
        {!forgot && !reset && (br.allow_registration || !login) && <p className="sub" style={{ textAlign: 'center', margin: '16px 0 0', cursor: 'pointer' }} onClick={() => { setMode(login ? 'register' : 'login'); setErr('') }}>
          {login ? 'New here? Create an account' : 'Have an account? Sign in'}</p>}
      </form>
      {login && br.demo_login && <div className="demo-box">
        <div><b>🔑 Admin login</b><span>Default account. Change the password after signing in.</span></div>
        <div className="cred"><span>User name</span><code>{br.demo_login.email}</code></div>
        <div className="cred"><span>Password</span><code>{br.demo_login.password}</code></div>
        <button type="button" className="btn ghost" onClick={() => { setF({ ...f, email: br.demo_login.email, password: br.demo_login.password }); setErr('') }}>Use these to sign in</button></div>}
    </section></div>)
}

function Users({ me }) {
  const [d, setD] = useState(null), [err, setErr] = useState(''), [ok, setOk] = useState(''), [nu, setNu] = useState({ name: '', email: '', password: '', role: 'user' }), [open, setOpen] = useState(false)
  useEffect(() => { api('/users').then(setD) }, [])
  const flash = m => { setOk(m); setTimeout(() => setOk(''), 3000) }
  const patch = async (id, b) => { setErr(''); try { setD(await api('/users/' + id, { method: 'PATCH', headers: JSONH, body: JSON.stringify(b) })) } catch (e) { setErr(e.message) } }
  const add = async e => { e.preventDefault(); setErr(''); try { setD(await api('/users', { method: 'POST', headers: JSONH, body: JSON.stringify(nu) })); setNu({ name: '', email: '', password: '', role: 'user' }); setOpen(false); flash('User created') } catch (x) { setErr(x.message) } }
  const reset = async u => { const p = prompt(`New password for ${u.name} (8+ characters, with a letter and a number):`); if (!p) return; setErr(''); try { await api(`/users/${u.id}/password`, { method: 'POST', headers: JSONH, body: JSON.stringify({ password: p }) }); flash('Password reset for ' + u.email) } catch (x) { setErr(x.message) } }
  if (!d) return <p>Loading…</p>
  return (<><div className="row" style={{ justifyContent: 'space-between' }}><div><h1>Users & Roles</h1><p className="sub">Manage who can use the system and what they can do.</p></div>
      <button className="btn" onClick={() => setOpen(!open)}>{open ? 'Cancel' : '+ Add user'}</button></div>
    {open && <form className="card" style={{ marginBottom: 16 }} onSubmit={add}><div className="grid g4">
      <div><label className="sub">Full name</label><input value={nu.name} onChange={e => setNu({ ...nu, name: e.target.value })} required /></div>
      <div><label className="sub">Email</label><input type="email" value={nu.email} onChange={e => setNu({ ...nu, email: e.target.value })} required /></div>
      <div><label className="sub">Password</label><input type="text" placeholder="8+ chars, letter + number" value={nu.password} onChange={e => setNu({ ...nu, password: e.target.value })} required /></div>
      <div><label className="sub">Role</label><select value={nu.role} onChange={e => setNu({ ...nu, role: e.target.value })}>{d.roles.map(r => <option key={r.name} value={r.name}>{r.label}</option>)}</select></div></div>
      <div className="row" style={{ marginTop: 12 }}><button className="btn">Create user</button><span className="sub" style={{ margin: 0 }}>Tell the person their password; they can change it under My Account.</span></div></form>}
    {err && <p className="auth-err">{err}</p>}{ok && <p style={{ color: '#16a34a', fontSize: 13 }}>{ok}</p>}
    <div className="card"><table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Last login</th><th>Status</th><th /></tr></thead><tbody>
      {d.users.map(u => <tr key={u.id}><td>{u.name}{u.id === me.id && <span className="tag g" style={{ marginLeft: 6 }}>you</span>}</td><td>{u.email}</td>
        <td><select value={u.role} disabled={u.id === me.id} onChange={e => patch(u.id, { role: e.target.value })}>{d.roles.map(r => <option key={r.name} value={r.name}>{r.label}</option>)}</select></td>
        <td>{u.last_login || '—'}</td>
        <td><button className="btn ghost" disabled={u.id === me.id} onClick={() => patch(u.id, { active: !u.active })}>{u.active ? 'Active ✓' : 'Disabled'}</button></td>
        <td><button className="btn ghost" onClick={() => reset(u)}>Reset password</button></td></tr>)}
    </tbody></table></div></>)
}

const PAGES = [['Dashboard', Dashboard, 'dashboard.view'], ['Image', ImagePage, 'detect.use'], ['Video', VideoPage, 'detect.use'],
  ['Live Camera', Webcam, 'detect.use'], ['Assistant', ChatPage, 'dashboard.view'], ['Camera Links', Cameras, 'camera.view'], ['Users & Roles', Users, 'users.manage'],
  ['Settings & Categories', SettingsPage, 'settings.manage'], ['Datasets', DatasetsPage, 'dataset.manage'],
  ['Training', TrainingPage, 'training.manage'], ['Models', ModelsPage, 'models.manage'],
  ['Tracking', TrackingPage, 'tracking.use'], ['History & Reports', HistoryPage, 'history.view'],
  ['Audit Log', AuditPage, 'audit.view'], ['My Account', AccountPage, 'dashboard.view']]

export default function App() {
  const [me, setMe] = useState(undefined), [p, setP] = useState(0), [ask, setAsk] = useState(false)
  useEffect(() => { api('/auth/me').then(setMe).catch(() => setMe(null)) }, [])
  if (me === undefined) return <p style={{ padding: 30 }}>Loading…</p>
  if (!me) return <Login onAuth={setMe} />
  const pages = PAGES.filter(x => me.permissions.includes(x[2])), Page = (pages[p] || pages[0] || [])[1]
  return (<div className="app"><aside><div className="logo">♻ Smart Waste AI</div>
    {pages.map(([t], i) => <button key={t} className={'nav' + (i === p ? ' on' : '')} onClick={() => setP(i)}>{t}</button>)}
    <div className="usercard">
      <div className="uc-row"><span className="avatar">{(me.name || me.email || '?').trim().charAt(0).toUpperCase()}</span>
        <div className="uc-txt"><b title={me.name}>{me.name}</b><span title={me.email}>{me.email}</span></div></div>
      <div className="uc-foot"><span className="rolepill">{me.role_label}</span>
        <button type="button" className="signout" onClick={() => setAsk(true)}><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 2v10" /><path d="M18.4 6.6a9 9 0 1 1-12.8 0" /></svg> Sign out</button></div></div></aside>
    {ask && <div className="modal-bg" onClick={() => setAsk(false)}><div className="modal" role="dialog" aria-modal="true" onClick={e => e.stopPropagation()}>
      <div className="modal-ic"><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 2v10" /><path d="M18.4 6.6a9 9 0 1 1-12.8 0" /></svg></div><h3>Sign out?</h3><p className="sub">You will need to sign in again to continue as <b>{me.name}</b>.</p>
      <div className="row" style={{ justifyContent: 'center' }}><button className="btn ghost" autoFocus onClick={() => setAsk(false)}>Stay signed in</button>
        <button className="btn red" onClick={() => { sessionStorage.removeItem('token'); setAsk(false); setMe(null) }}>Sign out</button></div></div></div>}
    <main>{Page ? <Page me={me} /> : <p>No access.</p>}</main></div>)
}
