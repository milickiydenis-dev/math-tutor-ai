import {useEffect,useRef,useState} from 'react'
import {usePrefs} from './i18n/preferences'
import copy from './i18n/assessment.json'
import {Voice,enableSessionVoice,queueVoice} from './Voice'
import {Speech} from './Speech'

type Reply={text:string;mode:'procedural'|'local_grounded'|'deterministic';voice:string[]}
type Topic='task'|'input'|'pause'|'time'
export function AssessmentTutor({session,status}:{session:number;status:string}){
  const {ui,explain}=usePrefs(),t=copy[ui]
  const [reply,setReply]=useState<Reply>()
  const [question,setQuestion]=useState('')
  const [busy,setBusy]=useState(false)
  const abort=useRef<AbortController|null>(null)
  const complete=status==='complete'
  async function speak(event:'intro'|'results'|'completion'|'help',topic:Topic='task',value=''){
    abort.current?.abort()
    const request=new AbortController()
    abort.current=request
    setBusy(true)
    try{
      const response=await fetch('/api/diagnostic/tutor',{method:'POST',signal:request.signal,
        headers:{'Content-Type':'application/json'},body:JSON.stringify({session,event,topic,language:explain,question:value})})
      if(!response.ok)throw Error()
      const next:Reply=await response.json()
      if(request.signal.aborted)return false
      setReply(next)
      queueVoice(next.voice)
      return true
    }catch{if(!request.signal.aborted)setReply(undefined);return false}
    finally{if(!request.signal.aborted)setBusy(false)}
  }
  useEffect(()=>{
    setReply(undefined)
    if(complete)void speak('completion').then(ok=>{if(ok)void speak('results')})
    else void speak('intro')
    return ()=>abort.current?.abort()
  },[session,complete,explain])
  return <section className="assessment-dialogue" aria-label={t.teacher}>
    <h3>{t.teacher}</h3>
    <Voice session/>
    <div aria-live="polite">
      {busy&&complete&&<p>{t.thinking}</p>}
      {reply&&<p lang={explain}>{reply.text}</p>}
      {reply&&complete&&reply.mode!=='procedural'&&<small>{reply.mode==='local_grounded'?t.model:t.fallback}</small>}
      {!reply&&!busy&&<button onClick={()=>{enableSessionVoice(true);void speak(complete?'results':'intro')}}>{t.listen}</button>}
    </div>
    {!complete&&<details>
      <summary>{t.help}</summary>
      <div className="assessment-help">
        {(['time','pause','input'] as const).map(topic=><button key={topic} disabled={busy} onClick={()=>void speak('help',topic)}>{t[topic]}</button>)}
      </div>
      <form onSubmit={event=>{event.preventDefault();if(question.trim())void speak('help','task',question)}}>
        <label>{t.question}<input value={question} maxLength={240} onChange={event=>setQuestion(event.target.value)}/></label>
        <button disabled={busy||!question.trim()}>{t.ask}</button>
      </form>
      <Speech disabled={busy} insert={value=>{setQuestion(value);void speak('help','task',value)}}/>
    </details>}
  </section>
}
