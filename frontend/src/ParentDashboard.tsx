import {useState} from 'react'
import {BarChart3,Download,ShieldCheck} from 'lucide-react'
import {usePrefs,languages,localDate,dictionaries,shell,type Lang} from './i18n/preferences'
import {parentText} from './i18n/parent'
import {tutorText} from './i18n/tutor'
import {lessons} from './i18n/lesson'
import {followProfile,refreshLearner} from './learner'
import './parent.css'

type Counts={attempts:number;independent:number;assisted:number}
type Skill={id:string;track:string;labels:Record<Lang,string>;available:boolean;
  metrics:null|{state:keyof typeof dictionaries.en.map.states;uncertainty:'low'|'moderate'|'high';weak:boolean;ready:boolean;retained:string|null;due:string|null;stage:number};
  history:(Counts&{day:string})[]}
type Preferences=Record<'ui'|'learn'|'explain',Lang>&{minutes:number;tracks:string[];skills:string[]}
type Dashboard={profiles:Record<string,string>;active:string;preferences:Preferences;weekly:Counts&{lessons:number};
 tracks:{id:string;labels:Record<Lang,string>}[];
 competencies:Skill[];recommendation:{skill:string;reason:keyof typeof lessons.en.reason;level:number}[];
 lessons:{created:string;completed:string|null;summary:{attempted:number;independent:number;assisted:number}}[]}

export function ParentDashboard(){
  const {ui}=usePrefs(),t=parentText[ui],auth=tutorText[ui]
  const [key,setKey]=useState('')
  const [data,setData]=useState<Dashboard>()
  const [prefs,setPrefs]=useState<Preferences>()
  const [target,setTarget]=useState('')
  const [name,setName]=useState('')
  const [skill,setSkill]=useState('')
  const [busy,setBusy]=useState(false)
  const [status,setStatus]=useState('')
  async function request(path:string,body?:object|string,confirm=false){
    const headers:Record<string,string>={'X-Parent-Key':key.trim()}
    if(body)headers['Content-Type']='application/json'
    if(confirm)headers['X-Confirm-Restore']='overwrite'
    const response=await fetch('/api/parent/'+path,{method:body?'POST':'GET',headers,cache:'no-store',
      body:typeof body==='string'?body:body?JSON.stringify(body):undefined})
    if(!response.ok)throw Error()
    return response.json()
  }
  async function perform(task:()=>Promise<void>){
    setBusy(true)
    setStatus('')
    try{await task()}catch{setStatus(data?t.error:auth.denied)}
    finally{setBusy(false)}
  }
  async function load(){
    const view:Dashboard=await request('dashboard')
    setData(view);setPrefs(view.preferences);setTarget(view.active)
    setSkill(view.competencies.find(x=>x.metrics)?.id??view.competencies[0].id)
  }
  if(!data||!prefs)return <form className="parent-gate" onSubmit={e=>{e.preventDefault();void perform(load)}}>
    <label>{auth.key}<input type="password" autoComplete="off" required maxLength={100} value={key} onChange={e=>setKey(e.target.value)}/></label>
    <button className="button" disabled={busy}><ShieldCheck size={18}/>{auth.unlock}</button>
    {status&&<p role="alert">{status}</p>}
  </form>
  const selected=data.competencies.find(x=>x.id===skill)!
  const m=selected.metrics
  const days=new Map<string,Counts>()
  for(const entry of selected.history){
    const totals=days.get(entry.day)??{attempts:0,independent:0,assisted:0}
    totals.attempts+=entry.attempts;totals.independent+=entry.independent;totals.assisted+=entry.assisted
    days.set(entry.day,totals)
  }
  const points=[...days].slice(-28)
  const peak=Math.max(1,...points.map(([,p])=>p.attempts))
  function nameOf(id:string){return data?.competencies.find(x=>x.id===id)?.labels[ui]??id}
  const date=(day:string)=>localDate(day,ui)
  return <div className="parent-dashboard">
    <h3><BarChart3 size={22}/>{t.title}</h3>
    <fieldset disabled={busy} className="parent-actions">
      <legend>{t.learner}</legend>
      <select aria-label={t.learner} value={target} onChange={e=>setTarget(e.target.value)}>
        {Object.entries(data.profiles).map(([id,label])=><option key={id} value={id}>{label||t.original}</option>)}
      </select>
      <button disabled={target===data.active} onClick={()=>perform(async()=>followProfile(await request('profile',{action:'switch',profile:target})))}>{t.switch}</button>
      <form onSubmit={e=>{e.preventDefault();void perform(async()=>followProfile(await request('profile',{action:'create',name})))}}>
        <input aria-label={t.new} placeholder={t.new} required maxLength={40} value={name} onChange={e=>setName(e.target.value)}/>
        <button>{t.create}</button>
      </form>
    </fieldset>
    {status&&<p role="status">{status}</p>}
    <section className="parent-panel"><h4>{t.week}</h4>
      <div className="parent-metrics">{([[data.weekly.attempts,t.attempts],[data.weekly.independent,t.independent],
        [data.weekly.assisted,t.assisted],[data.weekly.lessons,t.lessons]] as const).map(([value,label])=><div key={label}><b>{value}</b>{label}</div>)}</div>
    </section>
    <section className="parent-panel"><h4>{t.tracks}</h4>
      {data.tracks.map(track=>{
        const items=data.competencies.filter(x=>x.track===track.id), assessed=items.filter(x=>x.metrics).length
        const gaps=items.filter(x=>x.metrics?.weak).length
        const strengths=items.filter(x=>x.metrics?.ready).length
        return <div className="parent-track" key={track.id}><b>{track.labels[ui]}</b>
          <progress aria-label={track.labels[ui]+' · '+t.assessed} max={items.length} value={assessed}/>
          <small>{assessed}/{items.length} {t.assessed} · {strengths} {t.strength} · {gaps} {t.gap}</small>
        </div>
      })}
    </section>
    <section className="parent-panel"><h4>{t.history}</h4>
      <label>{t.history}<select value={skill} onChange={e=>setSkill(e.target.value)}>
        {data.competencies.map(s=><option key={s.id} value={s.id}>{s.labels[ui]} · {s.metrics?s.metrics.weak?t.gap:s.metrics.ready?t.strength:t.limited:t.unknown}</option>)}
      </select></label>
      {m?<><p><strong>{dictionaries[ui].map.states[m.state]}</strong> · {m.weak?t.gap:m.ready?t.strength:t.limited} · {t.uncertainty} {t[m.uncertainty]}</p>
        <p>{m.due&&t.due+' '+date(m.due)} · {t.stage} {m.stage}{m.retained?' · '+t.retained+' '+date(m.retained):''}</p></>:<p>{t.unknown}</p>}
      {!!points.length&&<div className="parent-chart" aria-label={t.perDay}>{points.map(([day,p])=><div key={day}>
        <time dateTime={day}>{date(day)}</time>
        <div className="parent-bar" style={{width:(100*p.attempts/peak)+'%'}} role="img"
          aria-label={p.attempts+' '+t.attempts+' · '+p.independent+' '+t.independent+' · '+p.assisted+' '+t.assisted}>
          <span style={{flex:p.independent}}/><span style={{flex:p.assisted}}/><span style={{flex:p.attempts-p.independent-p.assisted}}/>
        </div><small>{p.attempts} / {p.independent} / {p.assisted}</small>
      </div>)}<small>{t.attempts} / {t.independent} / {t.assisted}</small></div>}
    </section>
    <section className="parent-panel"><h4>{t.why}</h4><p>{t.explanation}</p><ol>
      {data.recommendation.map((r,i)=><li key={i}>{nameOf(r.skill)} · {lessons[ui].reason[r.reason]}
        {(data.preferences.skills.includes(r.skill)||data.preferences.tracks.includes(data.competencies.find(s=>s.id===r.skill)!.track))?' · '+t.priority:''}</li>)}
    </ol></section>
    <details className="parent-panel"><summary>{t.lessonHistory}</summary>
      {!data.lessons.length&&<p>{t.empty}</p>}
      {data.lessons.map((row,i)=><p key={i}>{date(row.created)} · {row.completed?t.completed:t.started} · {row.summary.attempted}/{row.summary.independent}/{row.summary.assisted}</p>)}
      {!!data.lessons.length&&<small>{t.attempts} / {t.independent} / {t.assisted}</small>}
    </details>
    <form className="parent-panel" onSubmit={e=>{e.preventDefault();void perform(async()=>{await request('profile',{action:'settings',preferences:prefs});refreshLearner()})}}>
      <fieldset disabled={busy}><legend>{t.priorities}</legend>
        {data.tracks.map(track=><label key={track.id}><input type="checkbox" checked={prefs.tracks.includes(track.id)}
          onChange={e=>setPrefs({...prefs,tracks:e.target.checked?[...prefs.tracks,track.id]:prefs.tracks.filter(x=>x!==track.id)})}/>{track.labels[ui]}</label>)}
        <label>{t.skills}<select multiple size={5} value={prefs.skills} onChange={e=>setPrefs({...prefs,skills:Array.from(e.target.selectedOptions,o=>o.value)})}>
          {data.competencies.filter(s=>s.available).map(s=><option key={s.id} value={s.id}>{s.labels[ui]}</option>)}
        </select></label>
        <label>{t.minutes}<select value={prefs.minutes} onChange={e=>setPrefs({...prefs,minutes:Number(e.target.value)})}>
          {[10,15,20,25].map(n=><option key={n}>{n}</option>)}</select></label>
        {(['ui','learn','explain'] as const).map(field=><label key={field}>{shell[ui][field]} <select
          value={prefs[field]} onChange={e=>setPrefs({...prefs,[field]:e.target.value as Lang})}>
          {Object.entries(languages).map(([id,label])=><option key={id} value={id}>{label}</option>)}
        </select></label>)}
        <button className="button">{t.save}</button>
      </fieldset>
    </form>
    <fieldset disabled={busy} className="parent-actions parent-panel">
      <button onClick={()=>perform(async()=>{
        const archive=await request('backup')
        const url=URL.createObjectURL(new Blob([JSON.stringify(archive)],{type:'application/json'}))
        const link=document.createElement('a');link.href=url;link.download='math-tutor-backup.json';link.click()
        setTimeout(()=>URL.revokeObjectURL(url),1000)
      })}><Download size={18}/>{t.export}</button>
      <label>{t.restore}<input type="file" accept=".json,application/json" onChange={e=>{
        const file=e.target.files?.[0];e.target.value=''
        if(file&&window.confirm(t.confirm))void perform(async()=>{
          if(file.size>32*1024*1024)throw Error()
          await request('restore',await file.text(),true);refreshLearner()
        })
      }}/></label>
    </fieldset>
  </div>
}
