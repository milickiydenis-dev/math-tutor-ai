import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Lightbulb, Pause, Play, Compass } from 'lucide-react'
import {usePrefs,dictionaries} from './i18n/preferences'
import { Answer,type Task } from './Exercise'
import { exerciseText } from './i18n/exercises'
import './diagnostic.css'
import copy from './i18n/assessment.json'
import {AssessmentResults} from './AssessmentResults'
import {useTutorActivity} from './TutorBridge'
import {learnerName,learnerNeedsOnboarding} from './learner'


type Session = {
  status: 'idle' | 'paused' | 'active' | 'complete'
  remaining: number; total: number; coverage: number
  done: number; limit: number; session_id?: number; question_id?: string
  generated_count: number
  budget?:number; elapsed?:number; reason?:string; assisted?:boolean
  question?: Task | { prompt: string; options: string[]; hint?: string; translations:Task['translations'] }
}

export function Diagnostic() {
  const {ui,learn,explain}=usePrefs()
  const t=dictionaries[ui].diagnostic
  const a=copy[ui]
  const [session, set] = useState<Session>()
  const [busy, lock] = useState(false)
  const [error, fail] = useState(false)
  const [level, setLevel] = useState(2)
  const [choice, select] = useState<number>()
  const [confidence, rate] = useState('')
  const [generated,mode] = useState(true)
  const [answer,setAnswer] = useState('')
  const [step,setStep] = useState('')
  const [minutes,setMinutes] = useState(15)
  const [elapsed,setElapsed] = useState(0)
  const [selected,setSelected]=useState<number>()
  const sessionTutor=useTutorActivity('diagnostics',session?.session_id?`${session.session_id}:${session.status}`:'',
    session?.status==='complete'?{review:selected}:{})
  const [newRequested]=useState(()=>sessionStorage.getItem('mt.new-assessment')==='yes')
  const inFlight=useRef(false)

  async function send(action?: string) {
    if(inFlight.current)return
    inFlight.current=true
    lock(true)
    fail(false)
    try {
      const response = await fetch('/api/diagnostic', action ? {
        method: 'POST', headers: {'Content-Type':'application/json'},
        body: JSON.stringify({action, level, minutes, generated, answer, step, session_id: session?.session_id,
          question_id: session?.question_id, ...(action === 'answer' && {choice, confidence:confidence || null})}),
      } : {})
      if (!response.ok) throw Error()
      const next: Session = await response.json()
      if (next.question_id !== session?.question_id) {
        select(undefined)
        setAnswer('')
        setStep('')
        rate('')
      }
      setElapsed(next.elapsed??0)
      if(next.session_id!==session?.session_id)setSelected(undefined)
      set(next)
    } catch { fail(true) }
    finally { inFlight.current=false; lock(false) }
  }
  useEffect(() => { void send() }, [])
  useEffect(()=>{
    if(!(sessionTutor.silent||sessionTutor.assessmentReady)||!session||session.budget||!['active','paused'].includes(session.status)||busy)return
    void send('time_remaining')
  },[sessionTutor.silent,sessionTutor.assessmentReady,session,busy])
  useEffect(()=>{
    if(newRequested)sessionStorage.removeItem('mt.new-assessment')
  },[newRequested])
  useEffect(()=>{
    if(session?.status!=='active'||!session.budget)return
    const base=performance.now(),spent=session.elapsed??0,budget=session.budget
    const tick=()=>{
      const current=Math.min(budget,spent+(performance.now()-base)/1000)
      setElapsed(current)
      if(current>=budget&&!inFlight.current)void send()
    }
    const timer=window.setInterval(tick,250)
    window.addEventListener('focus',tick)
    return ()=>{window.clearInterval(timer);window.removeEventListener('focus',tick)}
  },[session])
  if (error) return <section className="diag" role="alert">{t.error} <button onClick={() => send()}>{t.refresh}</button></section>
  if (!session) return <p role="status">{t.loading}</p>
  if(!sessionTutor.assessmentReady&&!sessionTutor.silent){
    return <section className="diag assessment assessment-entry">
      <Compass/><h2>{a.guidedTitle}</h2><p>{a.guidedIntro}</p>
      <button className="button" disabled={sessionTutor.owned} onClick={sessionTutor.startGuided}>{a.guidedStart}</button>
      <button onClick={sessionTutor.startSilent}>{a.silentStart}</button>
    </section>
  }
  if(!session.budget&&['active','paused'].includes(session.status))return <p role="status">{t.loading}</p>

  const q = session.question
  const translated=q?.translations[learn]
  const complete = session.status === 'complete'
  function finish(){
    if(window.confirm(a.finishConfirm))void send('finish')
  }
  function start(action:'start'|'resume'){
    if(action==='start'&&learnerNeedsOnboarding){
      lock(true)
      void sessionTutor.enroll({ui,learn,explain,nickname:learnerName,assessment_minutes:minutes})
        .finally(()=>lock(false))
      return
    }
    void send(action)
  }
  const format=(seconds:number)=>[Math.floor(seconds/60),Math.floor(seconds%60)].map(n=>String(n).padStart(2,'0')).join(':')
  const maximum = generated ? 12 : Math.min(12,session.remaining)
  return <section className="diag assessment" aria-busy={busy}>
    {session.budget&&!complete&&<div className="assessment-clock">
      <span>{a.elapsed} <b>{format(elapsed)}</b></span>
      <span>{a.remaining} <b>{format(Math.ceil(Math.max(0,session.budget-elapsed)))}</b></span>
    </div>}
    {session.status === 'paused' ? <>
      <Pause/><h2>{t.paused}</h2><p>{t.saved}</p>
      <div className="diag-bar">
        <button className="button" disabled={busy} onClick={() => start('resume')}><Play size={18}/>{t.resume}</button>
        <button disabled={busy} onClick={finish}>{a.finish}</button>
      </div>
    </> : q ? <>
      <div className="diag-bar">
        <strong>{t.question} {session.done+1}</strong>
        <button disabled={busy} onClick={() => send('pause')}><Pause size={17}/>{t.pause}</button>
        <button disabled={busy} onClick={finish}>{a.finish}</button>
      </div>
      {'id' in q ? <Answer {...{q,answer,setAnswer,step,setStep,busy}} hint={()=>send('hint')}/> : <>
      <h2 aria-live="polite">{translated?.prompt??q.prompt}</h2>
      <div className="answers" key={session.question_id}>
        {q.options.map((option,i) => <button key={i} disabled={busy} aria-pressed={choice===i}
          onClick={() => select(i)}><span>{i+1}</span>{translated?.options[i]??option}</button>)}
      </div>
      {!session.budget&&(q.hint ? <p className="hint" role="status"><Lightbulb/>{q.translations[explain]?.hints[0]??q.hint}</p> :
        <button disabled={busy} onClick={() => send('hint')}><Lightbulb size={18}/>{t.hint}</button>)}
      </>}
      {session.budget&&(session.assisted?<p className="hint" role="status">{a.supportText}</p>:
        <button disabled={busy} onClick={()=>send('hint')}><Lightbulb size={18}/>{a.support}</button>)}
      <div className="diag-bar">
        <label>{t.confidence}
          <select value={confidence} onChange={e => rate(e.target.value)}>
            {['','unsure','maybe','sure'].map((value,i) => <option key={value} value={value}>{t.choices[i]}</option>)}
          </select>
        </label>
        <button className="button" disabled={busy || ('id' in q ? !answer.trim() : choice===undefined)} onClick={() => send('answer')}>
          {t.next}<ArrowRight size={19}/>
        </button>
      </div>
    </> : <>
      {complete&&session.session_id?<AssessmentResults key={session.session_id} session={session.session_id} reason={session.reason}
        reviewActive={sessionTutor.assessmentReady} selected={selected} onSelect={setSelected}/>:
        <><Compass/><h2>{t.title}</h2><p>{a.instruction}</p></>}
      <details className="assessment-settings" open={!complete||newRequested}>
      <summary>{complete?a.more:t.title}</summary>
      <label>{a.duration}<select value={minutes} onChange={event=>setMinutes(Number(event.target.value))}>
        {[10,15,20,25].map(n=><option key={n} value={n}>{a.timed} · {n} {a.minutes}</option>)}
      </select></label>
      {!learnerNeedsOnboarding&&<label>{exerciseText[ui].source}<select value={generated?'generated':'curated'} onChange={e=>mode(e.target.value==='generated')}>
        <option value="generated">{exerciseText[ui].generated}</option>
        <option value="curated">{exerciseText[ui].curated}</option>
      </select></label>}
      {maximum > 0 ? <>
        <p>{t.info}</p>
        <div className="diag-bar">
          {!learnerNeedsOnboarding&&<label>{t.level}
            <select value={level} onChange={e => setLevel(Number(e.target.value))}>
              {t.levels.map((title,i) => <option key={i} value={i+1}>{title}</option>)}
            </select>
          </label>}
        </div>
        <button className={complete ? '' : 'button'} disabled={busy} onClick={() => start('start')}>
          {complete ? t.more : t.start}<ArrowRight size={18}/>
        </button>
        <small>{t.coverage} · {generated ? session.generated_count : session.coverage} {t.of} {session.total}
          {!generated && <> · {t.remaining} · {session.remaining}</>}</small>
      </> : <p>{t.exhausted}</p>}
      </details>
    </>}
  </section>
}

