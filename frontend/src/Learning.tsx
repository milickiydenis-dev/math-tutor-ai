import {useEffect,useState} from 'react'
import {ArrowRight, BookOpen, Pause, Play} from 'lucide-react'
import {Answer,type Task} from './Exercise'
import {lessonText as t,lessons} from './i18n/lesson'
import {usePrefs,shell,mathText,localDate,type Lang} from './i18n/preferences'
import teaching from './i18n/teaching.json'
import {tips} from './i18n/tips'
import {GuidedTutor} from './GuidedTutor'
import {AcademyLink} from './Academy'
import {onboardingText} from './i18n/onboarding'
import {ExerciseFigure,type ExerciseSpec} from './visual/ExerciseFigure'
import './learning.css'
import {ModelHelp} from './visual/Visual'
import {useTutorActivity} from './TutorBridge'

type Activity = {skill:string;phase:keyof typeof t.phase;reason:keyof typeof t.reason}
export type Lesson = {
  visual?:Task['visual']
  status:'idle'|'active'|'paused'|'complete'
  lesson:number; revision:number; index:number; minutes:number; school:boolean
  plan:Activity[]; recommendation:Activity[]
  skills:Record<string,{labels:Record<Lang,string>;goals:Record<Lang,string>;progress?:{due:string}}>
  question?:Task
  teaching_card?:{concept:string;misconception:string;question:string;application?:string;figure?:ExerciseSpec;example:{problem:string;answer:string;explanation:string}}
  alternative?:string
  localized_cards?:Record<Lang,NonNullable<Lesson['teaching_card']>&{alternative:string}>
  result?:{correct:boolean;steps:string[];solutions:string[]}
  summary:Record<'attempted'|'independent'|'assisted'|'skipped',number>
}

export function Learning(){
  const {ui,learn,explain}=usePrefs()
  const t=lessons[ui],txt=shell[ui]
  const [lesson,set]=useState<Lesson>()
  const [busy,lock]=useState(false)
  const [error,fail]=useState(false)
  const [answer,setAnswer]=useState('')
  const [step,setStep]=useState('')
  const [feedback,choose]=useState('')
  const sessionTutor=useTutorActivity('learning',lesson?.status==='active'?`${lesson.lesson}:${lesson.revision}`:'',
    lesson?.status==='active'?{lesson:lesson.lesson,revision:lesson.revision}:{},
    ()=>{if(lesson&&!busy&&(lesson.result||!lesson.question))void send('next')})
  async function send(action='',minutes=lesson?.minutes,school=lesson?.school){
    lock(true)
    fail(false)
    try{
      const url='/api/lesson'
      const response=await (action ? fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({action,minutes,school,revision:lesson?.revision,lesson:lesson?.lesson,
          answer,step,feedback:feedback||null})}) : fetch(minutes ? url+'?minutes='+minutes+'&school='+school : url))
      if(!response.ok) throw Error()
      const data:Lesson=await response.json()
      if(data.revision!==lesson?.revision && (data.index!==lesson?.index || data.lesson!==lesson?.lesson)){
        setAnswer('');setStep('');choose('')
        window.scrollTo(0,0)
      }
      set(data)
    } catch {fail(true)} finally {lock(false)}
  }
  useEffect(()=>{void send()},[])
  if(error) return <section className="diag" role="alert">{t.errors}<button onClick={()=>send()}>{t.refresh}</button></section>
  if(!lesson) return <p role="status">{t.loading}</p>
  const {status,skills,question:q,teaching_card:raw,result,summary,plan,index}=lesson
  const current=plan?.[index]
  const id=current?.skill
  const local=explain==='ru'?null:teaching[explain][id as keyof typeof teaching.en]
  const localized=lesson.localized_cards?.[explain]
  const card=raw&&localized?localized:raw&&local ? {...raw,...local,example:{...raw.example,explanation:local.explanation}}:raw
  const alt=explain==='ru'?lesson.alternative:localized?.alternative??local?.alternative??tips[id]?.[explain==='en'?0:1]??txt.unavailable
  function solution(value:string){
    const i=q?.options.indexOf(value)??-1
    return i>=0?q?.translations[learn]?.options[i]??value:mathText(value,learn)
  }
  const complete=status==='complete'
  const next=()=>send('next')
  return <section className={"diag lesson "+status} aria-busy={busy}>
    {status!=='idle'&&!sessionTutor.owned&&<GuidedTutor lesson={lesson} blocked={busy} advance={next}/>}
    {status==='idle'||complete ? <>
      {complete && <div className="lesson-summary">
        <h2>{t.ready}</h2>
        <div>{(['attempted','independent','assisted','skipped'] as const).map(key=>
          <span key={key}>{t[key]} <b>{summary[key]}</b></span>)}</div>
        {[...new Set(plan.map(s=>s.skill))].map(id=>skills[id].progress &&
          <p key={id}>{skills[id].labels[learn]} · {t.review} {localDate(skills[id].progress!.due,ui)}</p>)}
      </div>}
      <div className="diag-bar"><h2>{complete?t.updated:t.title}</h2><BookOpen/></div>
      <div className="durations">{[10,15,20,25].map(n=>
        <button key={n} disabled={busy} aria-pressed={lesson.minutes===n} onClick={()=>send('',n)}>{n} {t.minutes}</button>)}</div>
      <label className="school-priority"><input type="checkbox" checked={lesson.school} disabled={busy}
        onChange={e=>send('',lesson.minutes,e.target.checked)}/>{t.school}</label>
      <div className="lesson-goal">{t.goal} · {skills[lesson.recommendation[1].skill].goals[learn]}</div>
      <ol>{lesson.recommendation.map((s,i)=><li key={i}>
        <span>{t.phase[s.phase]}</span><b>{skills[s.skill].labels[learn]}</b><small>{t.reason[s.reason]}</small></li>)}</ol>
      <button className="button start-lesson" disabled={busy} onClick={()=>send('start')}>{t.start}<ArrowRight/></button>
      <small>{t.guidance}</small>
      <AcademyLink/>
      {complete&&<a className="academy-link" href="#homework">{onboardingText[ui].homework}<ArrowRight size={17}/></a>}
    </> : status==='paused' ? <>
      <h2>{t.paused}</h2>
      <button className="button resume" disabled={busy} onClick={()=>send('resume')}><Play/>{t.resume}</button>
    </> : <>
      <div className="diag-bar"><strong>{index+1} / {plan.length} · {t.phase[current.phase]}</strong>
        <button className="pause" disabled={busy} onClick={()=>send('pause')}><Pause size={16}/>{t.pause}</button></div>
      <progress value={index} max={plan.length} aria-label={t.title}/>
      <div className="lesson-goal"><b>{skills[current.skill].labels[learn]}</b> · {t.reason[current.reason]}</div>
      {current.phase==='challenge'&&<AcademyLink/>}
      <div className="workspace"><div className="desk">
      {card && current.phase==='concept' && <>
        <h2>{card.concept}</h2>
        <ExerciseFigure spec={card.figure} lang={explain}/>
        <div className="solution"><strong>{lessons[explain].example} · {card.example.problem} → {mathText(card.example.answer,explain)}</strong>
          <p>{mathText(card.example.explanation,explain)}</p></div>
        <p>{lessons[explain].note} · {card.misconception}</p>
        {card.application&&<p>{card.application}</p>}
      </>}
      {card && <p>{card.question}</p>}
      {current.phase==='reflect' && <h2>{t.reflection}</h2>}
      {q && <Answer voice {...{q,answer,step,setAnswer,setStep}} busy={busy||!!result} hint={()=>send('hint')}/>}
      {result && <div className="solution" role="status">
        <strong>{result.correct?t.correct:t.compare}</strong>
        {result.steps.map((s,i)=><p key={i}>{mathText(s,explain)}</p>)}
        <b>{t.answer} · {result.solutions.map(solution).join(' / ')}</b>
      </div>}
      {lesson.alternative && <p className="hint">{lessons[explain].alternative} · {alt}</p>}

      <div className="feedback"><small>{t.feedback}</small>
        {Object.entries(t.choices).map(([id,label])=><button key={id} disabled={busy}
          aria-pressed={feedback===id} onClick={()=>choose(id===feedback?'':id)}>{label}</button>)}
      </div>
      <div className="diag-bar">
        {!result && <button className="skip" disabled={busy} onClick={()=>send('skip')}>{t.skip}</button>}
        {q&&!result ? <button className="button submit" disabled={busy||!answer.trim()} onClick={()=>send('answer')}>{t.submit}</button>
          : <button className="button advance" disabled={busy} onClick={next}>
            {index===plan.length-1?t.finish:t.next}<ArrowRight size={18}/></button>}
      </div>
      </div>
      <div className="support">
        <div className="goal-panel"><BookOpen size={22}/><strong>{t.goal}</strong><p>{skills[id].goals[learn]}</p></div>
        <ModelHelp key={q?.id??index} command={q?.visual??lesson.visual} lang={explain}/>
      </div></div>
    </>}
  </section>
}

