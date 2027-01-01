import {usePrefs,mathText} from './i18n/preferences'
import {useEffect,useState} from 'react'
import {ArrowRight, Dumbbell} from 'lucide-react'
import {Answer,type Task} from './Exercise'
import {exerciseText} from './i18n/exercises'
import type {View} from './KnowledgeMap'
import {ModelHelp} from './visual/Visual'
import {clearVoice,queueVoice} from './Voice'
import {GuidedTutor} from './GuidedTutor'
import {useTutorActivity} from './TutorBridge'

export function Training(){
  const [view,setView] = useState<View>()
  const {ui:lang,learn,explain}=usePrefs()
  const [track,changeTrack] = useState('math')
  const [skill,changeSkill] = useState('')
  const [level,setLevel] = useState(0)
  const [q,setTask] = useState<Task>()
  const [busy,lock] = useState(false)
  const [error,fail] = useState(false)
  const [answer,setAnswer] = useState('')
  const [step,setStep] = useState('')
  const [guided,guide]=useState(false)
  const sessionTutor=useTutorActivity('practice',q?`${q.id}:${q.correct}`:'',q?{training:q.id}:{},
    ()=>{if(q?.correct!==undefined&&!busy)void send('start')})
  const t = exerciseText[lang]
  useEffect(()=>{
    fetch('/api/knowledge').then(r=>{if(!r.ok) throw Error(); return r.json()})
      .then((data:View)=>{
        const related=sessionStorage.getItem('mt.related')
        const relatedLevel=Number(sessionStorage.getItem('mt.related.level'))
        sessionStorage.removeItem('mt.related')
        sessionStorage.removeItem('mt.related.level')
        if(related&&data.generated.includes(related)){
          const domain=data.curriculum.competencies.find(c=>c.id===related)?.domain
          const selected=data.curriculum.domains.find(d=>d.id===domain)?.track
          if(selected){changeTrack(selected);changeSkill(related);setLevel([1,2,3].includes(relatedLevel)?relatedLevel:0)}
        }
        setView(data)
      }).catch(()=>fail(true))
  },[])
  async function send(action:string){
    clearVoice()
    lock(true)
    fail(false)
    try{
      const response = await fetch('/api/training?explanation='+explain,{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({action,track,skill:skill||null,language:learn,level,exercise_id:q?.id,answer,step})})
      if(!response.ok) throw Error()
      const result=await response.json()
      setTask(result)
      if(action!=='start'&&((!guided&&!sessionTutor.owned)||action==='hint'))queueVoice(result.voice)
      if(action==='start'){setAnswer('');setStep('')}
    }catch{fail(true)}
    finally{lock(false)}
  }
  const graph = view?.curriculum
  const supported = graph?.competencies.filter(c=>view?.generated.includes(c.id)) ?? []
  const skills = supported.filter(c=>graph?.domains.find(d=>d.id===c.domain)?.track===track)
  const finished = q?.correct!==undefined
  return <section className="diag training" lang={lang} aria-busy={busy}>
    {error && <p role="alert">{t.error}</p>}
    {!q ? <>
      <Dumbbell/>
      <div className="diag-bar"><h2>{t.progress}</h2>
      </div>
      <label>{t.track}<select value={track} onChange={e=>{changeTrack(e.target.value);changeSkill('')}}>
        {graph?.tracks.map(item=><option key={item.id} value={item.id}>{item.labels[lang]}</option>)}
      </select></label>
      <label>{t.skill}<select value={skill} onChange={e=>changeSkill(e.target.value)}>
        <option value="">{t.all}</option>
        {skills.map(item=><option key={item.id} value={item.id}>{item.labels[lang]}</option>)}
      </select></label>
      <label>{t.level}<select value={level} onChange={e=>setLevel(Number(e.target.value))}>
        {[0,1,2,3].map(n=><option key={n} value={n}>{n||t.auto}</option>)}
      </select></label>
      <button className="button" disabled={busy||!skills.length} onClick={()=>send('start')}>{t.start}<ArrowRight/></button>
      <small>{t.available} · {supported.length} / {graph?.competencies.length}</small>
    </> : <>
      <div className="diag-bar">
        <strong>{supported.find(c=>c.id===q.skill)?.labels[lang]} · {q.level}</strong>
        <button disabled={busy} onClick={()=>{clearVoice();setTask(undefined);fail(false);guide(false)}}>{t.back}</button>
      </div>
      {!sessionTutor.owned&&<GuidedTutor training={q} blocked={busy} onMode={guide}/>}
      <Answer voice {...{q,answer,setAnswer,step,setStep}} busy={busy||finished} hint={()=>send('hint')}/>
      <ModelHelp command={q.visual} lang={explain} key={q.id}/>
      {finished ? <>
        <div className="solution" role="status">
          <h3>{q.correct ? q.assisted ? t.assisted : t.correct : t.review}</h3>
          {q.guidance?<p lang={explain}>{q.guidance}</p>:q.mistake&&<p>{exerciseText[explain].mistakes[q.mistake]}</p>}
          <strong>{t.solution}</strong>
          {q.steps?.map((s,i)=><p key={i}>{mathText(s,explain)}</p>)}
          <b>{t.answer} · {mathText(q.solutions?.join(' / ')??'',learn)}</b>
          {q.reflection&&<p lang={explain}>{q.reflection}</p>}
        </div>
        <button className="button" disabled={busy} onClick={()=>send('start')}>{t.next}<ArrowRight/></button>
      </> : <button className="button" disabled={busy||!answer.trim()} onClick={()=>send('answer')}>{t.submit}</button>}
    </>}
  </section>
}

