import {useEffect,useRef,useState} from 'react'
import {MessageCircle,Send,Square} from 'lucide-react'
import {usePrefs,shell,type Lang} from './i18n/preferences'
import {tutorText} from './i18n/tutor'
import type {Lesson} from './Learning'
import type {Action} from './visual/protocol'
import {Visual} from './visual/Visual'
import './tutor.css'
import {Speech} from './Speech'
import {Voice,queueVoice,beginQuestion,finishQuestion,interrupt} from './Voice'

type Turn={question:string;reply:string;language:Lang;mode:string}
export function Tutor({lesson,advance,blocked}:{lesson:Lesson;advance:()=>void;blocked:boolean}){
  const {ui,learn,explain}=usePrefs(),t=tutorText[ui]
  const [text,write]=useState('')
  const [reply,show]=useState('')
  const [asked,record]=useState('')
  const [lang,setLang]=useState(explain)
  const [past,history]=useState<Turn[]>([])
  const [mode,source]=useState('')
  const [busy,working]=useState(false)
  const [action,move]=useState('')
  const [visual,model]=useState<Action>()
  const controller=useRef<AbortController|null>(null)
  useEffect(()=>{
    const abort=new AbortController()
    fetch('/api/tutor',{signal:abort.signal}).then(r=>r.ok?r.json():[]).then(history).catch(()=>{})
    return ()=>{abort.abort();if(controller.current){controller.current.abort();finishQuestion(controller.current)}}
  },[])
  async function ask(question:string,intent?:string){
    if(busy||blocked||!question.trim())return
    if(reply)history(old=>[...old,{question:asked,reply,language:lang,mode}].slice(-4))
    const abort=new AbortController()
    controller.current=abort
    beginQuestion(abort)
    setLang(explain);working(true);show('');model(undefined);move('');source('');record(question);write('')
    try{
      const response=await fetch('/api/tutor',{method:'POST',signal:abort.signal,headers:{'Content-Type':'application/json'},
        body:JSON.stringify({lesson:lesson.lesson,revision:lesson.revision,text:question,language:explain,learning:learn,intent})})
      if(!response.ok||!response.body)throw Error()
      const stream=response.body.pipeThrough(new TextDecoderStream()).getReader()
      let buffer='',done=false
      for(;;){
        const part=await stream.read()
        if(abort.signal.aborted)return
        if(part.done)break
        buffer+=part.value
        const lines=buffer.split('\n')
        buffer=lines.pop()!
        for(const line of lines){
          if(!line)continue
          const event=JSON.parse(line)
          if(event.mode){source(event.mode);setLang(event.language||explain);queueVoice(event.voice)}
          if(event.delta)show(value=>value+event.delta)
          if(event.status==='done'){done=true;move(event.action);model(event.visual)}
        }
      }
      if(!done)throw Error()
    }catch{finishQuestion(abort,!abort.signal.aborted);source(abort.signal.aborted?'stop':'error')}
    finally{finishQuestion(abort);controller.current=null;working(false)}
  }
  return <section className="tutor">
    <strong><MessageCircle size={20}/>{shell[ui].tutor}</strong>
    <Voice/>
    {past.length>0&&<details><summary>{t.history}</summary>{past.map((row,i)=><div key={i}>
      <b>{row.question}</b><p lang={row.language}>{row.reply}</p></div>)}</details>}
    {asked&&<p className="asked">{asked}</p>}
    <div role="status">{busy&&!reply?t.thinking:mode==='fallback'?t.fallback:mode==='local'?t.local:
      mode==='error'?t.error:mode==='stop'?t.stop:''}</div>
    {reply&&<p className="reply" lang={lang}>{reply}</p>}
    {visual&&<Visual command={visual} lang={lang}/>}
    {action==='generate_related_practice'&&<a className="button" href="#practice" onClick={()=>
      sessionStorage.setItem('mt.related',lesson.plan[lesson.index].skill)}>{t.practice}</a>}
    {action==='next_activity'&&<button disabled={busy||blocked} onClick={advance}>{t.next}</button>}
    {!busy&&<div className="suggestions">
      {['fallback','error','stop'].includes(mode)&&<button disabled={blocked} onClick={()=>ask(asked)}>{t.retry}</button>}
      {[t.hint,t.visual,t.other].map((q,i)=><button key={q} disabled={blocked} onClick={()=>ask(q,
        ['progressive_hint','request_visualization','change_teaching_strategy'][i])}>{q}</button>)}
    </div>}
    <Speech insert={write} disabled={blocked}/>
    <form onSubmit={e=>{e.preventDefault();void ask(text)}}>
      <textarea aria-label={t.ask} placeholder={t.ask} rows={2} maxLength={360} value={text}
        onChange={e=>write(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();void ask(text)}}}/>
      {busy?<button type="button" onClick={interrupt}><Square size={15}/>{t.cancel}</button>:
        <button className="button" disabled={blocked||!text.trim()}><Send size={16}/>{t.send}</button>}
    </form>
  </section>
}

