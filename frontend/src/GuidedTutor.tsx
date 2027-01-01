import {useEffect,useRef,useState} from 'react'
import {MessageCircle,MicOff,Send,Square} from 'lucide-react'
import {usePrefs,shell,type Lang} from './i18n/preferences'
import {tutorText} from './i18n/tutor'
import copy from './i18n/guided.json'
import {conversationText} from './i18n/conversation'
import type {Lesson} from './Learning'
import type {Task} from './Exercise'
import type {Action} from './visual/protocol'
import {Visual} from './visual/Visual'
import {Speech} from './Speech'
import {Voice,queueVoice,beginQuestion,finishQuestion,interrupt,useVoiceState,enableSessionVoice} from './Voice'
import './tutor.css'

type Turn={question?:string;reply:string;language:Lang;mode?:string}
type Capabilities={model:boolean;voice:boolean;microphone:boolean;voice_fallback?:boolean;
  state:'starting'|'ready'|'idle'|'unavailable'}
type Intent='progressive_hint'|'request_visualization'|'change_teaching_strategy'

export function GuidedTutor({lesson,training,blocked,onMode,advance}:{lesson?:Lesson;training?:Task;blocked:boolean;
  onMode?:(active:boolean)=>void;advance?:()=>void}){
  const {ui,learn,explain}=usePrefs(),t=tutorText[ui],g=copy[ui]
  const [guided,guide]=useState(false)
  const [voice,speak]=useState(true)
  const [auto,continuous]=useState(false)
  const [muted,mute]=useState(false)
  const [capable,capabilities]=useState<Capabilities>()
  const [turns,setTurns]=useState<Turn[]>([])
  const [text,write]=useState('')
  const [mode,setMode]=useState('')
  const [busy,working]=useState(false)
  const [visual,showVisual]=useState<Action>()
  const voiceState=useVoiceState()
  const controller=useRef<AbortController|null>(null)
  const announcement=useRef<AbortController|null>(null)
  const intro=useRef('')
  const outcome=useRef('')
  const previous=useRef<string|undefined>(undefined)
  const [action,setAction]=useState('')
  const completed=useRef<string[]>([])
  const target=training?.id??(lesson?.status==='active'?lesson.lesson+'-'+lesson.index:'')
  const result=training?.correct!==undefined||lesson?.result?.correct!==undefined
  const active=!!target
  const subject={lesson:lesson?.lesson??0,revision:lesson?.revision??0,training:training?.id,
    language:explain}
  function refresh(){
    return fetch('/api/guided/status?language='+explain,{cache:'no-store'}).then(r=>{
      if(!r.ok)throw Error()
      return r.json()
    }).then(capabilities).catch(()=>capabilities({model:false,voice:false,microphone:false,state:'unavailable'}))
  }
  useEffect(()=>{
    void refresh()
    const update=()=>void refresh()
    window.addEventListener('focus',update)
    window.addEventListener('mt-profile',update)
    window.addEventListener('mt-mic',update)
    const mic=new BroadcastChannel('mt-mic')
    const sound=new BroadcastChannel('mt-voice')
    mic.onmessage=update
    sound.onmessage=e=>{if(e.data==='profile')update()}
    return ()=>{mic.close();sound.close();window.removeEventListener('focus',update);
      window.removeEventListener('mt-profile',update);window.removeEventListener('mt-mic',update)}
  },[explain])
  useEffect(()=>{
    if(!guided)return
    const timer=window.setInterval(()=>void refresh(),1300)
    return ()=>window.clearInterval(timer)
  },[guided,explain])
  useEffect(()=>()=>{controller.current?.abort();announcement.current?.abort();interrupt()},[])
  function remember(turn:Turn){setTurns(old=>[...old,turn].slice(-18))}
  async function announce(event:'intro'|'result'|'summary',transition=false){
    announcement.current?.abort()
    const abort=new AbortController()
    announcement.current=abort
    try{
      const response=await fetch('/api/guided/announce',{method:'POST',signal:abort.signal,headers:{'Content-Type':'application/json'},
        body:JSON.stringify({...subject,event,transition,completed:completed.current})})
      if(!response.ok)throw Error()
      const data=await response.json()
      if(abort.signal.aborted)return
      remember({reply:data.text,language:data.language})
      queueVoice(data.voice)
    }catch{if(!abort.signal.aborted)setMode('error')}
    finally{if(announcement.current===abort)announcement.current=null}
  }
  useEffect(()=>{
    if(!guided||blocked)return
    if(lesson?.status==='complete'){
      guide(false);onMode?.(false);continuous(false)
      interrupt();void announce('summary')
      return
    }
    if(!active)return
    if(intro.current!==target){
      const transition=!!intro.current
      intro.current=target
      outcome.current=''
      controller.current?.abort()
      setMode('');setAction('');showVisual(undefined);write('')
      if(!result)void announce('intro',transition)
    }
    if(result&&outcome.current!==target){
      outcome.current=target
      if(training&&!completed.current.includes(training.id))completed.current=[...completed.current,training.id].slice(-24)
      void announce('result')
    }
  },[active,guided,blocked,target,result,lesson?.status])
  useEffect(()=>{
    if(lesson?.status==='paused'){
      controller.current?.abort();announcement.current?.abort();interrupt()
      guide(false);continuous(false);onMode?.(false)
    }
  },[lesson?.status])
  async function ask(question:string,intent?:Intent){
    if(!guided||controller.current||blocked||!active||!question.trim())return
    const abort=new AbortController()
    controller.current=abort
    announcement.current?.abort()
    beginQuestion(abort)
    working(true);write('');setMode('')
    try{
      const response=await fetch('/api/tutor',{method:'POST',signal:abort.signal,headers:{'Content-Type':'application/json'},
        body:JSON.stringify({...subject,text:question,learning:learn,intent,guided:true,
          previous:previous.current})})
      if(!response.ok||!response.body)throw Error()
      const stream=response.body.pipeThrough(new TextDecoderStream()).getReader()
      let buffer='',reply='',language=explain,outcome='',done=false
      for(;;){
        const part=await stream.read()
        if(abort.signal.aborted)return
        if(part.done)break
        buffer+=part.value
        const lines=buffer.split('\n');buffer=lines.pop()!
        for(const line of lines){
          if(!line)continue
          const event=JSON.parse(line)
          if(event.mode){outcome=event.mode;language=event.language||explain;setMode(outcome);queueVoice(event.voice)}
          if(event.delta)reply+=event.delta
          if(event.status==='done'){done=true;showVisual(event.visual);setAction(event.action)}
        }
      }
      if(!done)throw Error()
      remember({question,reply,language,mode:outcome})
      if(training)previous.current=training.id
    }catch{setMode(abort.signal.aborted?'stop':'error');finishQuestion(abort,!abort.signal.aborted)}
    finally{finishQuestion(abort);controller.current=null;working(false)}
  }
  function start(){
    intro.current='';outcome.current='';previous.current=undefined;completed.current=[]
    setTurns([]);setMode('');mute(false);guide(true);onMode?.(true)
    enableSessionVoice(voice)
    void refresh()
  }
  function end(){
    guide(false);onMode?.(false);continuous(false);interrupt()
    if(intro.current)void announce('summary')
  }
  const status=busy?t.thinking:mode==='fallback'?t.fallback:mode==='local'?t.local:
    mode==='error'?t.error:mode==='stop'?t.stop:capable?.model?g.available:capable?g.unavailable:t.thinking
  return <section className="tutor guided-tutor" aria-label={g.guided}>
    <strong><MessageCircle size={20}/>{guided?g.guided:g.independent}</strong>
    {!guided&&active&&<div className="guided-controls">
      <label><input type="checkbox" checked={voice} onChange={e=>speak(e.target.checked)}/>{g.voice}</label>
      <button type="button" className="start-guided" disabled={blocked||busy} onClick={start}>{g.start}</button>
    </div>}
    {(active||turns.length>0)&&<Voice/>}
    {(guided||turns.length>0)&&<div className="guided-log" aria-live="polite">
      {turns.map((turn,i)=><div key={i}>
        {turn.question&&<p className="asked">{turn.question}</p>}
        <p className="reply" lang={turn.language}>{turn.reply}</p>
      </div>)}
    </div>}
    {guided&&active&&<>
      <p className="guided-status" role="status">{
        voiceState.turn==='listening'||voiceState.turn==='speaking'||voiceState.turn==='transcribing'?
          conversationText[ui][voiceState.turn]:busy?t.thinking:capable?.state==='starting'?g.starting:
          capable?.state==='ready'?g.ready:capable?.state==='unavailable'?g.unavailable:status}</p>
      {mode==='fallback'&&<small>{t.fallback}</small>}
      {mode==='local'&&<small>{t.local}</small>}
      {voice&&capable?.voice_fallback&&<p>{g.voiceFallback}</p>}
      {voice&&!capable?.voice&&capable&&<p>{g.noVoice}</p>}
      <p>{g.separate}</p>
      {visual&&<Visual command={visual} lang={explain}/>}
      {action==='next_activity'&&advance&&<button type="button" disabled={blocked||busy} onClick={advance}>{t.next}</button>}
      {action==='generate_related_practice'&&lesson&&<a href="#practice" onClick={()=>
        sessionStorage.setItem('mt.related',lesson.plan[lesson.index].skill)}>{t.practice}</a>}
      <div className="guided-controls">
        <button type="button" onClick={()=>{mute(!muted);if(!muted)continuous(false)}}><MicOff size={16}/>{muted?g.unmute:g.mute}</button>
        <label><input type="checkbox" checked={auto} disabled={muted||!capable?.microphone||!capable.voice||!voiceState.enabled}
          onChange={e=>continuous(e.target.checked)}/>{g.auto}</label>
        <button type="button" disabled={blocked} onClick={end}>{g.end}</button>
      </div>
      {!muted&&<Speech insert={value=>void ask(value)} disabled={blocked}
        confirmLabel={({en:'Confirm and discuss',ru:'Подтвердить и обсудить',de:'Bestätigen und besprechen'})[ui]}
        previewNote={g.preview} autoTurn={auto&&capable?.microphone&&voiceState.enabled&&voiceState.waiting&&!result&&!busy&&voiceState.phase==='ended'?voiceState.completed:undefined}
        onCancel={()=>continuous(false)}/>}
      <div className="suggestions">
        {([['progressive_hint',t.hint],['request_visualization',t.visual],['change_teaching_strategy',t.other]] as const).map(([intent,label])=>
          <button type="button" key={intent} disabled={busy||blocked} onClick={()=>void ask(label,intent)}>{label}</button>)}
      </div>
      <form onSubmit={e=>{e.preventDefault();void ask(text)}}>
        <textarea value={text} onChange={e=>write(e.target.value)} aria-label={g.talk} placeholder={g.talk} rows={2} maxLength={360}/>
        {busy?<button type="button" onClick={interrupt}><Square size={15}/>{t.cancel}</button>:
          <button className="button" disabled={blocked||!text.trim()}><Send size={16}/>{t.send}</button>}
      </form>
    </>}
    {!guided&&!turns.length&&!active&&<small>{shell[ui].tutor}</small>}
  </section>
}
