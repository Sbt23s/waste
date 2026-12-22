import React, { useState } from 'react'
import { api, send, Msg } from '../api.jsx'

export function AccountPage({ me }) {
  const [f, setF] = useState({ current: '', new: '', again: '' }), [err, setErr] = useState(''), [ok, setOk] = useState('')
  const set = k => e => setF({ ...f, [k]: e.target.value })
  const submit = async e => {
    e.preventDefault(); setErr(''); setOk('')
    if (f.new !== f.again) { setErr('The two new passwords do not match'); return }
    try { await send('/auth/password', 'POST', { current: f.current, new: f.new }); setOk('Password changed. Use the new one next time you sign in.'); setF({ current: '', new: '', again: '' }) }
    catch (x) { setErr(x.message) }
  }
  return (<>
    <h1>My Account</h1><p className="sub">Your sign-in details.</p>
    <div className="grid g2" style={{ alignItems: 'start' }}>
      <div className="card"><h3 style={{ marginTop: 0 }}>Profile</h3>
        <p><span className="sub">Name</span><br /><b>{me.name}</b></p><p><span className="sub">Email</span><br /><b>{me.email}</b></p>
        <p><span className="sub">Role</span><br /><b>{me.role_label}</b></p></div>
      <form className="card" onSubmit={submit}><h3 style={{ marginTop: 0 }}>Change password</h3>
        <p><label className="sub">Current password</label><input type="password" autoComplete="current-password" value={f.current} onChange={set('current')} required /></p>
        <p><label className="sub">New password (8+ characters, with a letter and a number)</label><input type="password" autoComplete="new-password" value={f.new} onChange={set('new')} required /></p>
        <p><label className="sub">New password again</label><input type="password" autoComplete="new-password" value={f.again} onChange={set('again')} required /></p>
        <Msg e={err} />{ok && <p style={{ color: '#16a34a', fontSize: 13 }}>{ok}</p>}
        <button className="btn">Change password</button></form></div></>)
}
