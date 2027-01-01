import {useEffect,useState} from 'react'
import {ArrowRight,CircleCheck} from 'lucide-react'
import {usePrefs,type Lang,localDate} from './i18n/preferences'
import copy from './i18n/assessment.json'

type Labels=Record<Lang,string>
type Status='strength'|'possible_gap'|'insufficient'|'unassessed'
type Reason='prerequisite'|'support'|'priority'|'probe'|'review'|'transfer'
type Finding={label:Labels;status:Status;count:number;level:number|null;assisted:number;
  confidence:'high'|'moderate'|null;strategies:Record<string,number>;
  levels:Record<string,{independent:number;correct:number;assisted:number}>}
type GradedItem={id:number;skill:string;correct:boolean;assisted:boolean;
  translations:Partial<Record<Lang,{prompt:string;submitted:string|null;steps:string[];solutions:string[]}>>}
type Report={assessed:number;total:number;attempts:number;session_attempts:number;
  tracks:Record<string,{tested:number;total:number;strengths:number;gaps:number}>;
  track_labels:Record<string,Labels>;skills:Record<string,Finding>;review_items:GradedItem[];
  programme:{revision:number;minutes:number;school:boolean;days:{date:string;skill:string;
    track:string;label:Labels;objective:Labels;reason:Reason;evidence:number;due:string|null;
    review?:{label:Labels}}[]}}

export function AssessmentResults({session,reason,reviewActive,selected,onSelect}:{session:number;reason?:string;
  reviewActive:boolean;selected?:number;onSelect:(id:number)=>void}){
  const {ui,learn,explain}=usePrefs(),t=copy[ui]
  const [report,setReport]=useState<Report>()
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState(false)
  const [refresh,reload]=useState(0)
  useEffect(()=>{
    const request=new AbortController()
    void fetch('/api/diagnostic/results/'+session,{signal:request.signal}).then(response=>{
      if(!response.ok)throw Error()
      return response.json()
    }).then(setReport).catch(()=>{if(!request.signal.aborted)setError(true)})
    return ()=>request.abort()
  },[session,refresh])
  async function startLesson(){
    if(!report)return
    setBusy(true);setError(false)
    try{
      const latest=await fetch('/api/lesson')
      if(!latest.ok)throw Error()
      const current=await latest.json()
      if(current.status==='active'||current.status==='paused'){
        location.hash='#learning'
        return
      }
      const response=await fetch('/api/lesson',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({action:'start',programme_revision:report.programme.revision})})
      if(!response.ok)throw Error()
      location.hash='#learning'
    }catch{setError(true);reload(n=>n+1)}
    finally{setBusy(false)}
  }
  const groups=[['strength',t.strength],['possible_gap',t.gap],['insufficient',t.insufficient],
    ['unassessed',t.unassessed]] as const
  const reasons={...t,support:t.development}
  const focus=selected??report?.review_items.find(item=>!item.correct)?.id??
    report?.review_items.find(item=>item.assisted)?.id??report?.review_items[0]?.id
  return <section className="assessment-results">
    <div className="assessment-title"><CircleCheck size={26}/><h2>{t.report}</h2></div>
    <p role="status">{reason==='time'?t.expired:t.finished}</p>
    {error&&<button onClick={()=>{setError(false);reload(n=>n+1)}}>{t.report} ↻</button>}
    {report&&<>
      <p>{t.observed} <strong>{report.assessed} / {report.total}</strong> · {t.answered} {report.session_attempts}</p>
      {!!report.review_items.length&&<section aria-label={t.reviewAnswers} className="assessment-review">
        <h3>{t.reviewAnswers}</h3>
        <ol>{report.review_items.map(item=>{
          const local=item.translations[learn]??item.translations[explain]
          const verified=item.translations[explain]
          return <li key={item.id} data-correct={item.correct} data-assisted={item.assisted}>
            <strong>{item.correct?t.answerCorrect:t.answerIncorrect}{item.assisted&&' · '+t.answerAssisted}</strong>
            <p lang={learn}>{local?.prompt??report.skills[item.skill].label[learn]}</p>
            <p>{local?.submitted?t.submitted+' · '+local.submitted:t.answerUnavailable}</p>
            {reviewActive&&<button type="button" aria-pressed={focus===item.id}
              onClick={()=>onSelect(item.id)}>{focus===item.id?t.discussingTask:t.discussTask}</button>}
            {verified&&<details><summary>{t.verifiedExplanation}</summary>
              {verified.steps.map((step,i)=><p key={i} lang={explain}>{step}</p>)}
              <b lang={explain}>{verified.solutions.join(' / ')}</b>
            </details>}
          </li>
        })}</ol>
      </section>}
      <div className="assessment-tracks">
        {Object.entries(report.tracks).map(([id,track])=><div key={id}>
          <div className="diag-bar"><b>{report.track_labels[id][ui]}</b><span>{track.tested} / {track.total}</span></div>
          <progress value={track.tested} max={track.total} aria-label={report.track_labels[id][ui]}/>
          <small>{t.strength} {track.strengths} · {t.gap} {track.gaps}</small>
        </div>)}
      </div>
      {groups.map(([id,label])=>{
        const list=Object.entries(report.skills).filter(([,skill])=>skill.status===id)
        return <details key={id} open={id==='strength'||id==='possible_gap'}>
          <summary>{label} · {list.length}</summary>
          {list.length?<ul>{list.map(([key,skill])=><li key={key}>
            <strong lang={learn}>{skill.label[learn]}</strong>
            {!!skill.count&&<small> · {skill.count} {t.evidence} · {skill.assisted} {t.assisted}
              {skill.confidence&&' · '+t.confidence+' '+t[skill.confidence]}
              {skill.level&&' · '+t.difficulty+' '+skill.level}
              {!!Object.keys(skill.strategies).length&&' · '+t.steps+' '+Object.values(skill.strategies).reduce((a,b)=>a+b,0)}
            </small>}
            {!!skill.count&&<div>{Object.entries(skill.levels).map(([level,stats])=>
              <small key={level}> {level} · {stats.correct}/{stats.independent} {t.independent}{stats.assisted>0&&
                ` · ${stats.assisted} ${t.assisted}`} </small>)}</div>}
            {!!Object.keys(skill.strategies).length&&<div><small>{
              ({priority:{en:"Multiplication before addition",ru:"Умножение до сложения",de:"Multiplikation vor Addition"},
                brackets:{en:"Working inside parentheses",ru:"Действие внутри скобок",de:"Rechnen in der Klammer"},
                variable:{en:"Combining like terms",ru:"Приведение подобных слагаемых",de:"Gleichartige Terme zusammenfassen"},
                linear:{en:"Isolating the variable term",ru:"Выделение члена с переменной",de:"Variablenterm isolieren"}} as Record<string,Labels>)[key]?.[ui]
            }</small></div>}
          </li>)}</ul>:<p>{t.empty}</p>}
        </details>
      })}
      <h3>{t.programme} · {report.programme.minutes} {t.minutes}</h3>
      <ol className="assessment-days">{report.programme.days.map(day=><li key={day.date}>
        <small>{localDate(day.date,ui)} · {report.track_labels[day.track][ui]}</small>
        <b lang={learn}>{day.label[learn]}</b>
        <p lang={learn}>{day.objective[learn]}</p>
        <small>{reasons[day.reason]} · {day.evidence} {t.evidence}</small>
        {day.review&&<small>{t.reviewLater} · <span lang={learn}>{day.review.label[learn]}</span></small>}
      </li>)}</ol>
      <button className="button" disabled={busy} onClick={startLesson}>{t.startLesson}<ArrowRight size={18}/></button>
    </>}
  </section>
}
