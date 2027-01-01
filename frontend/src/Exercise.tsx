import {usePrefs,shell,type Lang} from './i18n/preferences'
import { Lightbulb } from 'lucide-react'
import { exerciseText } from './i18n/exercises'
import {Speech} from './Speech'
import {ExerciseFigure,type ExerciseSpec} from './visual/ExerciseFigure'

export type Task = {
  translations:Record<Lang,{prompt:string;options:string[];hints:string[]}>
  visual?:import('./visual/protocol').Action
  id:string; skill:string; level:number; language:Lang; prompt:string; options:string[]
  intermediate:boolean; hints:string[]; more:boolean
  correct?:boolean; assisted?:boolean; steps?:string[]; solutions?:string[]
  guidance?:string; reflection?:string
  render?:{figure?:ExerciseSpec}
  mistake?:keyof typeof exerciseText.ru.mistakes
}

export function Answer({q,answer,step,setAnswer,setStep,hint,busy,voice}:{
  voice?:boolean
  q:Task; answer:string; step:string; setAnswer:(v:string)=>void; setStep:(v:string)=>void
  hint:()=>void; busy:boolean
}) {
  const {ui,learn,explain}=usePrefs()
  const t=exerciseText[ui], display=q.translations?.[learn]??(q.language===learn?q:null)
  const hints=q.translations?.[explain]?.hints??(q.language===explain?q.hints:q.hints.map(()=>shell[ui].unavailable))
  if(!display)return <p role="alert">{shell[ui].unavailable}</p>
  return <>
    <h2 lang={learn} aria-live="polite">{display.prompt}</h2>
    <ExerciseFigure spec={q.render?.figure} lang={learn}/>
    {q.intermediate && <label>{t.step} · {t.steps[q.skill as keyof typeof t.steps]}
      <input maxLength={96} disabled={busy} value={step} onChange={e=>setStep(e.target.value)}/>
    </label>}
    {q.options.length ? <div className="answers">
      {q.options.map((option,i)=><button key={option} disabled={busy} aria-pressed={answer===option}
        onClick={()=>setAnswer(option)}>{display.options[i]}</button>)}
    </div> : <label>{t.answer}
      <input className="final-answer" autoComplete="off" disabled={busy} maxLength={96}
        value={answer} onChange={e=>setAnswer(e.target.value)}/>
    </label>}
    {voice&&!busy&&<Speech key={q.id} math disabled={busy} options={display.options}
      insert={v=>setAnswer(q.options.length?q.options[display.options.indexOf(v)]:v)}/>}
    {hints.map(h=><p lang={explain} className="hint" key={h}><Lightbulb/>{h}</p>)}
    {q.more && q.correct===undefined && <button className="get-hint" disabled={busy} onClick={hint}>
      <Lightbulb size={18}/>{t.hint} {q.hints.length+1}
    </button>}
  </>
}

