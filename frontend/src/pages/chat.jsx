import React, { useEffect, useRef, useState } from 'react'
import { api, tok, BIO } from '../api.jsx'

const HELLO = 'Hi! I am your waste assistant. Ask me whether something is **biodegradable** or not, how to dispose of it, or how to use this app. You can **type, speak** or **send a photo**.\n\nவணக்கம்! தமிழிலும் கேட்கலாம்.'
const CHIPS = ['Is paper biodegradable?', 'பிளாஸ்டிக் பாட்டில் மக்குமா?', 'How do I use Live Camera?', 'What does Tracking do?']
const SR = typeof window !== 'undefined' ? (window.SpeechRecognition || window.webkitSpeechRecognition) : null
const TTS = typeof window !== 'undefined' && 'speechSynthesis' in window
const isTamil = t => /[\u0B80-\u0BFF]/.test(t)

// tiny safe markdown: **bold**, *italic*, bullet lines. Builds React nodes, never raw HTML.
function inline(t, k) {
  const out = []; const re = /\*\*(.+?)\*\*|\*(.+?)\*|`(.+?)`/g; let last = 0, m, i = 0
  while ((m = re.exec(t))) {
    if (m.index > last) out.push(t.slice(last, m.index))
    out.push(m[1] ? <b key={k + '-' + i++}>{m[1]}</b> : m[2] ? <em key={k + '-' + i++}>{m[2]}</em> : <code key={k + '-' + i++}>{m[3]}</code>)
    last = m.index + m[0].length
  }
  if (last < t.length) out.push(t.slice(last))
  return out
}
function Md({ text }) {
  const lines = (text || '').split('\n'); const out = []; let list = []
  const flush = () => { if (list.length) { out.push(<ul key={'u' + out.length}>{list}</ul>); list = [] } }
  lines.forEach((ln, i) => {
    const b = ln.match(/^\s*(?:[-•*]|\d+\.)\s+(.*)$/)
    if (b) list.push(<li key={i}>{inline(b[1], i)}</li>)
    else { flush(); if (ln.trim()) out.push(<p key={i}>{inline(ln, i)}</p>) }
  })
  flush()
  return <div className="md">{out}</div>
}

function ImageResult({ r }) {
  return (<div className="cb-res">
    <img src={r.annotated} alt="Detected waste" />
    <div className="cb-chips">
      <span className="cb-chip all">Total {r.total}</span>
      <span className="cb-chip b">Biodegradable {r.biodegradable}</span>
      <span className="cb-chip d">Non-Bio / Dry {r.non_biodegradable}</span></div>
    {r.items.length > 0 && <table className="cb-tbl"><thead><tr><th>Item</th><th>Group</th><th style={{ textAlign: 'right' }}>No.</th></tr></thead>
      <tbody>{r.items.map((x, i) => <tr key={i}><td>{x.label}</td><td><span className={'tag ' + (x.group === BIO ? 'b' : 'd')}>{x.group === BIO ? 'Biodegradable' : 'Non-Bio / Dry'}</span></td><td style={{ textAlign: 'right' }}><b>{x.count}</b></td></tr>)}</tbody></table>}
  </div>)
}

const Ico = ({ d, s = 20 }) => <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">{d}</svg>
const I = {
  chat: <><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z" /><path d="M8.5 11h7M8.5 14h4" /></>,
  close: <path d="M6 6l12 12M18 6L6 18" />,
  img: <><rect x="3" y="4" width="18" height="16" rx="3" /><circle cx="9" cy="10" r="1.8" /><path d="M21 16l-5-5-8 8" /></>,
  send: <><path d="M22 2L11 13" /><path d="M22 2l-7 20-4-9-9-4z" /></>,
  mic: <><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></>,
  spk: <><path d="M11 5L6 9H3v6h3l5 4z" /><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13" /></>,
  mute: <><path d="M11 5L6 9H3v6h3l5 4z" /><path d="M16 9l5 6M21 9l-5 6" /></>,
  plus: <path d="M12 5v14M5 12h14" />,
}

export function ChatWidget() {
  const [open, setOpen] = useState(false), [msgs, setMsgs] = useState([{ role: 'assistant', content: HELLO }]), [text, setText] = useState(''), [busy, setBusy] = useState(false)
  const [file, setFile] = useState(null), [prev, setPrev] = useState(''), [cfg, setCfg] = useState(null), [over, setOver] = useState(false)
  const [lang, setLang] = useState('en'), [listening, setListening] = useState(false), [readAloud, setReadAloud] = useState(false), [speaking, setSpeaking] = useState(-1), [note, setNote] = useState('')
  const end = useRef(null), fileRef = useRef(null), boxRef = useRef(null), abort = useRef(null), rec = useRef(null)
  const textRef = useRef(''), sendRef = useRef(null), voiceRef = useRef(false), msgsRef = useRef(msgs)
  textRef.current = text; msgsRef.current = msgs

  useEffect(() => { if (open && !cfg) api('/chat/config').then(setCfg).catch(() => {}) }, [open])
  useEffect(() => { end.current && end.current.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [msgs, busy, open])
  useEffect(() => () => { abort.current && abort.current.abort(); try { rec.current && rec.current.abort() } catch (e) {} if (TTS) speechSynthesis.cancel() }, [])
  useEffect(() => { if (!file) { setPrev(''); return } const u = URL.createObjectURL(file); setPrev(u); return () => URL.revokeObjectURL(u) }, [file])
  useEffect(() => { if (open) setTimeout(() => boxRef.current && boxRef.current.focus(), 120) }, [open])
  useEffect(() => { if (!note) return; const t = setTimeout(() => setNote(''), 6000); return () => clearTimeout(t) }, [note])

  // ---------- text to speech (Tamil / English) ----------
  const stopSpeak = () => { if (TTS) speechSynthesis.cancel(); setSpeaking(-1) }
  const speak = (raw, idx) => {
    if (!TTS) { setNote('Your browser cannot read text aloud. Use Chrome or Edge.'); return }
    speechSynthesis.cancel()
    const clean = (raw || '').replace(/[*_`#>]/g, '').replace(/^\s*[-•]\s+/gm, '').replace(/\s+/g, ' ').trim()
    if (!clean) return
    const ta = isTamil(clean), want = ta ? 'ta' : 'en', vs = speechSynthesis.getVoices()
    const v = vs.find(x => x.lang.toLowerCase().startsWith(want + '-in')) || vs.find(x => x.lang.toLowerCase().startsWith(want))
    if (ta && !v) setNote('No Tamil voice on this device. In Windows: Settings > Time & language > Speech > add Tamil voice (or use Microsoft Edge).')
    const parts = clean.match(/[^.!?।]+[.!?।]*/g) || [clean]
    setSpeaking(idx)
    parts.forEach((p, i) => {
      const u = new SpeechSynthesisUtterance(p.trim()); u.lang = v ? v.lang : (ta ? 'ta-IN' : 'en-IN'); if (v) u.voice = v
      if (i === parts.length - 1) { u.onend = () => setSpeaking(-1); u.onerror = () => setSpeaking(-1) }
      speechSynthesis.speak(u)
    })
  }

  // ---------- speech to text (real time) ----------
  const stopMic = () => { try { rec.current && rec.current.stop() } catch (e) {} }
  const startMic = () => {
    if (!SR) { setNote('Voice typing needs Google Chrome or Microsoft Edge.'); return }
    if (listening) { stopMic(); return }
    stopSpeak()
    const r = new SR(); rec.current = r
    r.lang = lang === 'ta' ? 'ta-IN' : 'en-IN'; r.interimResults = true; r.continuous = true
    const base = textRef.current.trim() ? textRef.current.trim() + ' ' : ''
    let finalT = ''
    r.onresult = e => {
      let interim = ''
      for (let i = e.resultIndex; i < e.results.length; i++) { const t = e.results[i][0].transcript; if (e.results[i].isFinal) finalT += t + ' '; else interim += t }
      setText((base + finalT + interim).trim())
    }
    r.onerror = e => {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') setNote('Microphone is blocked. Click the lock icon in the address bar and allow the microphone.')
      else if (e.error === 'no-speech') setNote('I did not hear anything. Tap the mic and speak again.')
      else if (e.error === 'language-not-supported') setNote('This browser does not support voice typing in that language.')
      else if (e.error !== 'aborted') setNote('Voice typing stopped (' + e.error + ').')
    }
    r.onend = () => {
      setListening(false)
      if (textRef.current.trim() && sendRef.current) { voiceRef.current = true; sendRef.current() }
    }
    try { r.start(); setListening(true) } catch (e) { setNote('Could not start the microphone.') }
  }

  const pick = f => {
    if (!f) return
    if (!f.type.startsWith('image/')) { setNote('Please choose an image file (JPG or PNG).'); return }
    setFile(f)
  }
  const patchLast = fn => setMsgs(m => { const c = m.slice(); c[c.length - 1] = fn(c[c.length - 1]); return c })

  const send = async (q0) => {
    const q = (typeof q0 === 'string' ? q0 : textRef.current).trim()
    const f = file, byVoice = voiceRef.current; voiceRef.current = false
    if (busy || (!q && !f)) return
    stopSpeak(); setText(''); setFile(null); setBusy(true)
    const history = msgsRef.current.filter(m => !m.err && !m.result).map(m => ({ role: m.role, content: m.content })).filter((m, i) => !(i === 0 && m.role === 'assistant'))
    const idx = msgsRef.current.length + 1
    setMsgs(m => [...m, { role: 'user', content: q || 'What waste is in this photo?', img: f ? URL.createObjectURL(f) : '' }, { role: 'assistant', content: '', pending: true }])
    let answer = ''
    try {
      if (f) {
        const fd = new FormData(); fd.append('file', f); fd.append('question', q)
        const r = await fetch('/api/chat/image', { method: 'POST', headers: { Authorization: 'Bearer ' + tok() }, body: fd })
        const j = await r.json().catch(() => ({}))
        if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Could not read the photo')
        answer = j.reply; patchLast(() => ({ role: 'assistant', content: j.reply, result: j }))
      } else {
        const ac = new AbortController(); abort.current = ac
        const r = await fetch('/api/chat/stream', { method: 'POST', signal: ac.signal, headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + tok() }, body: JSON.stringify({ messages: [...history, { role: 'user', content: q }] }) })
        if (r.status === 401) { sessionStorage.removeItem('token'); location.reload(); return }
        if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(typeof j.detail === 'string' ? j.detail : 'The assistant is not available right now') }
        const rd = r.body.getReader(), dec = new TextDecoder(); let acc = ''
        for (;;) { const { done, value } = await rd.read(); if (done) break; acc += dec.decode(value, { stream: true }); patchLast(() => ({ role: 'assistant', content: acc, pending: true })) }
        answer = acc || 'No answer came back. Please try again.'; patchLast(() => ({ role: 'assistant', content: answer }))
      }
      if (answer && (readAloud || byVoice)) speak(answer, idx)
    } catch (e) {
      if (e.name !== 'AbortError') patchLast(() => ({ role: 'assistant', content: e.message || 'Something went wrong. Please try again.', err: true }))
    }
    setBusy(false)
  }
  sendRef.current = send
  const clear = () => { abort.current && abort.current.abort(); stopMic(); stopSpeak(); setBusy(false); setFile(null); setText(''); setMsgs([{ role: 'assistant', content: HELLO }]) }
  const onKey = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }

  return (<>
    {!open && <button className="cw-fab" onClick={() => setOpen(true)} aria-label="Open waste assistant" title="Waste assistant"><Ico d={I.chat} s={28} /></button>}
    {open && <div className={'cw-panel' + (over ? ' over' : '')} role="dialog" aria-label="Waste assistant" onDragOver={e => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={e => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]) }}>
      <div className="cw-head">
        <span className="cw-logo">♻</span>
        <div className="cw-title"><b>Waste Assistant</b><span className={cfg && cfg.configured ? 'on' : ''}><i />{cfg ? (cfg.configured ? 'Smart mode · Groq' : 'Basic mode') : 'Online'}</span></div>
        <button className={'cw-ic' + (readAloud ? ' on' : '')} onClick={() => { setReadAloud(!readAloud); if (readAloud) stopSpeak() }} title={readAloud ? 'Reading answers aloud: on' : 'Read answers aloud: off'} aria-label="Toggle read aloud"><Ico d={readAloud ? I.spk : I.mute} s={18} /></button>
        <button className="cw-ic" onClick={clear} title="New chat" aria-label="New chat"><Ico d={I.plus} s={18} /></button>
        <button className="cw-ic" onClick={() => { stopMic(); stopSpeak(); setOpen(false) }} title="Close" aria-label="Close"><Ico d={I.close} s={18} /></button></div>
      <div className="chat-log" aria-live="polite">
        {msgs.map((m, i) => (<div key={i} className={'cm ' + m.role}>
          <span className="cm-av">{m.role === 'user' ? 'Y' : '♻'}</span>
          <div className="cm-col">
            <div className={'cm-b' + (m.err ? ' err' : '')}>
              {m.img && <img className="cm-img" src={m.img} alt="Your upload" />}
              {m.pending && !m.content ? <span className="typing"><i /><i /><i /></span> : <Md text={m.content} />}
              {m.result && <ImageResult r={m.result} />}</div>
            {m.role === 'assistant' && !m.pending && !m.err && i > 0 && <button className={'cm-spk' + (speaking === i ? ' on' : '')} onClick={() => speaking === i ? stopSpeak() : speak(m.content, i)} aria-label="Listen"><Ico d={I.spk} s={14} /> {speaking === i ? 'Stop' : 'Listen'}</button>}</div></div>))}
        {msgs.length === 1 && <div className="chips">{CHIPS.map(c => <button key={c} className="chip" onClick={() => send(c)}>{c}</button>)}</div>}
        <div ref={end} /></div>
      {note && <div className="cw-note" role="status">{note}</div>}
      {prev && file && <div className="chat-prev"><img src={prev} alt="" /><span>{file.name}</span><button className="x" aria-label="Remove photo" onClick={() => setFile(null)}>✕</button></div>}
      {listening && <div className="cw-listen"><span className="wave"><i /><i /><i /><i /></span>Listening ({lang === 'ta' ? 'Tamil' : 'English'}) … speak now, tap the mic to finish</div>}
      <div className="chat-in">
        <input ref={fileRef} type="file" accept="image/*" hidden onChange={e => { pick(e.target.files[0]); e.target.value = '' }} />
        <button className="attach" title="Upload a waste photo" aria-label="Upload a photo" onClick={() => fileRef.current.click()}><Ico d={I.img} /></button>
        <button className="langbtn" onClick={() => setLang(lang === 'en' ? 'ta' : 'en')} disabled={listening} title="Speaking language" aria-label="Speaking language">{lang === 'en' ? 'EN' : 'த'}</button>
        <button className={'attach mic' + (listening ? ' live' : '')} onClick={startMic} title={listening ? 'Stop and send' : 'Speak (voice typing)'} aria-label="Voice typing"><Ico d={I.mic} /></button>
        <textarea ref={boxRef} rows={1} maxLength={1500} placeholder={file ? 'Ask about the photo (optional)…' : 'Type or tap the mic…'} value={text} onChange={e => { setText(e.target.value); e.target.style.height = 'auto'; e.target.style.height = Math.min(110, e.target.scrollHeight) + 'px' }} onKeyDown={onKey} />
        <button className="sendbtn" disabled={busy || (!text.trim() && !file)} onClick={() => send()} aria-label="Send"><Ico d={I.send} /></button></div>
    </div>}
  </>)
}
