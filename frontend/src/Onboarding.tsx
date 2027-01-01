import {useContext,useEffect,useState} from 'react'
import {ArrowRight,Compass} from 'lucide-react'
import {onboardingText} from './i18n/onboarding'
import {languages,shell,usePrefs,type Lang} from './i18n/preferences'
import type {View} from './KnowledgeMap'
import {learnerName} from './learner'
import {hardwareText} from './i18n/hardware'
import {conversationText} from './i18n/conversation'
import assessmentText from './i18n/assessment.json'
import {TutorBridge} from './TutorBridge'
import './onboarding.css'

export type Lifecycle={new:boolean;nickname:string;provisional:boolean;initial_status:string|null;
  initial_count:number;pending_homework:number}

export function Onboarding({tracks}:{tracks:View['curriculum']['tracks']}){
  const current=usePrefs()
  const t=onboardingText[current.ui],labels=shell[current.ui]
  const {ready,startGuided,owned,enroll,active}=useContext(TutorBridge)
  const [stage,setStage]=useState(ready?1:0)
  useEffect(()=>{if(ready)setStage(s=>Math.max(1,s))},[ready])
  const [language,setLanguage]=useState({ui:current.ui,learn:current.learn,explain:current.explain})
  const [minutes,setMinutes]=useState(15)
  const [assessmentMinutes,setAssessmentMinutes]=useState(15)
  const assessment=assessmentText[current.ui]
  const [nickname,setNickname]=useState(learnerName)
  const [age,setAge]=useState('')
  const [school,setSchool]=useState('')
  const [interests,setInterests]=useState<string[]>([])
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState(false)
  const [hardware,setHardware]=useState<{recommended:'economy'|'standard'|'performance';voices:string[]}>()
  useEffect(()=>{
    void fetch('/api/beta/setup').then(r=>r.json()).then(data=>{
      if(data.installed)setHardware({recommended:data.hardware.recommended,voices:data.voices})
    }).catch(()=>{})
  },[])
  async function begin(){
    setBusy(true);setError(false)
    try{
      if(!await enroll({...language,minutes,assessment_minutes:assessmentMinutes,nickname:nickname.trim(),age:age?Number(age):null,
        school_year:school?Number(school):null,interests}))throw Error()
    }catch{setError(true)}
    finally{setBusy(false)}
  }
  return <section className="onboarding panel">
    <div className="onboarding-mark"><Compass size={29}/></div>
    <h2>{stage===0?t.start:stage===1?t.setup:t.about}</h2>
    {stage===0&&hardware&&<div className="beta-setup">
      <p>{hardwareText[current.ui].recommended} · {hardwareText[current.ui][hardware.recommended]}</p>
      <p>{conversationText[current.ui].voices} · {hardware.voices.map(code=>languages[code as Lang]).join(', ')||'—'}</p>
    </div>}
    {stage===0?<><p>{assessment.instruction}</p><button className="button" disabled={owned&&!ready}
      onClick={()=>ready?setStage(1):startGuided()}>{t.start}<ArrowRight size={18}/></button></>:
    <form onSubmit={e=>{e.preventDefault();if(stage===1)setStage(2);else void begin()}}>
      {stage===1?<><p>{t.description}</p><div className="onboarding-grid">
        {(['ui','learn','explain'] as const).map(field=><label key={field}>{labels[field]}
          <select value={language[field]} onChange={e=>setLanguage({...language,[field]:e.target.value as Lang})}>
            {Object.entries(languages).map(([id,name])=><option key={id} value={id}>{name}</option>)}
          </select></label>)}
        <label>{assessment.lessonDuration}
          <select value={minutes} onChange={e=>setMinutes(Number(e.target.value))}>
            {[10,15,20,25].map(n=><option key={n}>{n}</option>)}
          </select></label>
        <label>{assessment.duration}
          <select value={assessmentMinutes} onChange={e=>setAssessmentMinutes(Number(e.target.value))}>
            {[10,15,20,25].map(n=><option key={n}>{n}</option>)}
          </select></label>
      </div></>:<><div className="onboarding-grid">
        <label>{t.nickname}<input maxLength={40} autoComplete="off" value={nickname} onChange={e=>setNickname(e.target.value)}/></label>
        <label>{t.age}<input type="number" min={5} max={19} value={age} onChange={e=>setAge(e.target.value)}/></label>
        <label>{t.school}<input type="number" min={1} max={13} value={school} onChange={e=>setSchool(e.target.value)}/></label>
      </div><p>{t.freedom}</p>
      <fieldset><legend>{t.interests}</legend>{tracks.map(track=><label key={track.id}>
        <input type="checkbox" checked={interests.includes(track.id)} onChange={e=>setInterests(e.target.checked
          ?[...interests,track.id]:interests.filter(id=>id!==track.id))}/>{track.labels[current.ui]}</label>)}</fieldset></>}
      {error&&<p role="alert">{labels.offline}</p>}
      <div className="onboarding-actions">
        <button type="button" disabled={busy} onClick={()=>setStage(stage-1)}>{t.back}</button>
        <button className="button" disabled={busy||!active}>{stage===1?t.next:t.check}<ArrowRight size={18}/></button>
      </div>
    </form>}
  </section>
}
