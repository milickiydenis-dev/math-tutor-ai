import {useCallback,useEffect,useRef,useState,type ReactNode} from 'react'
import {MessageCircle,Pause,Send,Square} from 'lucide-react'
import {usePrefs,type Lang} from './i18n/preferences'
import {conversationText} from './i18n/conversation'
import guided from './i18n/guided.json'
import copy from './i18n/tutorSession.json'
import teacherText from './i18n/teacher.json'
import type {TeacherRuntime} from './TeacherVoice'
import {Speech} from './Speech'
import {Voice,enableSessionVoice,queueVoice,interrupt,stopCapture,useVoiceState,beginQuestion,finishQuestion} from './Voice'
import {Visual} from './visual/Visual'
import type {Action} from './visual/protocol'
import {TutorBridge,type Registration,type Workspace,type WorkspaceActivity} from './TutorBridge'
import {markEnrolled} from './learner'
import './tutor-shell.css'

type Intent='progressive_hint'|'request_visualization'|'change_teaching_strategy'
type Reply={voice?:string[];language?:Lang;visual?:Action;suggestion?:'next'|'practice'|'results'|'learning';
  navigate?:Workspace;practice?:{skill:string;level:number}}
type Session={session?:number;status:'idle'|'offered'|'active'|'paused'|'complete';workspace?:Workspace;objective?:string;
  turns:{id:number;kind:string;mode:string;question?:string;reply:string;language:Lang}[];response?:Reply}
type Capability={state:'idle'|'starting'|'ready'|'unavailable';model_name?:string;
  microphone:boolean;microphone_ready?:boolean;voice:boolean;voice_enabled?:boolean;
  voice_provider?:'fast'|'cpu'|'cuda'|'omnivoice'|null;teacher_runtime?:TeacherRuntime}

export function TutorShell({page,children}:{page:Workspace;children:ReactNode}){
  const {ui,learn,explain}=usePrefs(),t=copy[ui],g=guided[ui]
  const [session,setSession]=useState<Session>({status:'idle',turns:[]})
  const [consent,setConsent]=useState(false)
  const [silent,setSilent]=useState(false)
  const [audio,setAudio]=useState(true)
  const [hands,setHands]=useState(false)
  const [muted,setMuted]=useState(false)
  const [text,setText]=useState('')
  const [error,setError]=useState(false)
  const [busy,setBusy]=useState('')
  const [capable,setCapability]=useState<Capability>()
  const [reply,setReply]=useState<Reply>()
  const [observed,observe]=useState<{page:Workspace;activity:WorkspaceActivity}|null>(null)
  const [readyHome,setReadyHome]=useState(false)
  const [refresh,refreshWork]=useState(0)
  const [showArchive,archive]=useState(false)
  const voice=useVoiceState()
  const request=useRef<AbortController|null>(null)
  const target=useRef<Workspace|undefined>(undefined)
  const last=useRef('')
  const log=useRef<HTMLDivElement|null>(null)
  const active=consent&&session.status==='active'
  const offered=consent&&session.status==='offered'
  const live=active||offered
  const activity=observed?.page===page?observed.activity:undefined
  const register=useCallback((area:Workspace,value:WorkspaceActivity|null)=>{
    observe(old=>value?{page:area,activity:value}:old?.page===area?null:old)
  },[])
  useEffect(()=>{
    const abort=new AbortController()
    void fetch('/api/tutor/session',{signal:abort.signal}).then(response=>{
      if(!response.ok)throw Error()
      return response.json()
    }).then(data=>{if(!request.current)setSession(data)}).catch(()=>{})
    return ()=>{abort.abort();request.current?.abort();interrupt()}
  },[])
  useEffect(()=>{
    let current=true
    const load=()=>void fetch('/api/guided/status?language='+explain,{cache:'no-store'}).then(response=>{
      if(!response.ok)throw Error()
      return response.json()
    }).then(data=>{if(current)setCapability(data)}).catch(()=>{if(current)setCapability({state:'unavailable',voice:false,microphone:false})})
    load()
    const timer=window.setInterval(load,consent?1600:4000)
    return ()=>{current=false;window.clearInterval(timer)}
  },[consent,explain])
  useEffect(()=>{if(log.current)log.current.scrollTop=log.current.scrollHeight},[session.turns.length,session.turns.at(-1)?.id])
  useEffect(()=>{
    if(target.current===page)target.current=undefined
    if(busy==='question'){request.current?.abort();interrupt()}
    setError(false)
    if(page!=='diagnostics')setSilent(false)
    setReply(undefined)
  },[page])
  async function send(event:string,question='',intent?:Intent,registration?:Registration){
    if(request.current)return false
    const controller=new AbortController()
    request.current=controller
    setBusy(event)
    setError(false)
    if(event==='question'){
      beginQuestion(controller)
      setText('')
      setReply(undefined)
    }
    try{
      const response=await fetch('/api/tutor/session',{method:'POST',signal:controller.signal,
        headers:{'Content-Type':'application/json'},body:JSON.stringify({event,page,session:session.session??0,
          language:explain,learning:learn,activity:activity?.ref??{},text:question,intent,
          ...(registration&&{registration,silent})})})
      if(!response.ok)throw Error()
      const next:Session=await response.json()
      if(controller.signal.aborted)return false
      if(registration){
        markEnrolled()
        const {ui,learn,explain}=registration
        window.dispatchEvent(new CustomEvent('mt-onboarded',{detail:{ui,learn,explain}}))
      }
      setSession(next)
      if(next.response){
        setReply(next.response)
        if(next.response.voice)queueVoice(next.response.voice)
      }
      if(next.response?.navigate){
        const section=next.response.navigate
        setReadyHome(section==='home')
        if(section!==page){
          target.current=section
          location.hash='#'+section
        }else refreshWork(n=>n+1)
      }
      if(event==='pause'||event==='finish'){
        setHands(false);setMuted(false)
        if(event==='pause')refreshWork(n=>n+1)
      }
      return true
    }catch{if(!controller.signal.aborted)setError(true);return false}
    finally{finishQuestion(controller);request.current=null;setBusy('')}
  }
  useEffect(()=>{
    if(!active||busy||error||target.current)return
    if(session.workspace!==page){
      void send('visit')
      return
    }
    const key=activity&&page+':'+activity.key
    if(!key||key===last.current)return
    last.current=key
    void send('observe')
  },[active,page,session.workspace,activity?.key,busy,error])
  function activate(speak=audio){
    enableSessionVoice(speak)
    setSilent(false)
    setConsent(true);setHands(false);setMuted(false)
    last.current=''
    void send('activate')
  }
  function converse(value:string){
    if(offered){
      if(/^(yes([, ]+(i.m )?ready)?|i.m ready|let.s (start|go)|да([, ]+(я )?готов[а]?)?|готов[а]?|начнём|ja([, ]+ich bin bereit)?|ich bin bereit|los geht.s)[.?! ]*$/i.test(value.trim())){
        void send('ready')
      }else setError(true)
    }else if(active&&value.trim())void send('question',value)
  }
  function open(workspace:Workspace){
    interrupt()
    location.hash='#'+workspace
  }
  function suggested(){
    if(reply?.suggestion==='next')activity?.next?.()
    if(reply?.suggestion==='results')open('diagnostics')
    if(reply?.suggestion==='learning')open('learning')
    if(reply?.suggestion==='practice'&&reply.practice){
      sessionStorage.setItem('mt.related',reply.practice.skill)
      sessionStorage.setItem('mt.related.level',String(reply.practice.level))
      if(page==='practice')refreshWork(n=>n+1)
      else open('practice')
    }
    setReply(undefined)
  }
  function independent(){
    request.current?.abort()
    interrupt()
    setHands(false);setConsent(false);setMuted(false);setReply(undefined)
    if(page==='diagnostics')setSilent(true)
    enableSessionVoice(false)
  }
  const lastTurn=session.turns.at(-1)
  const lastStatus=voice.turn!=='idle'?conversationText[ui][voice.turn]:
    busy==='activate'?t.wait:busy==='question'?conversationText[ui].thinking:
    capable?.state==='starting'?g.starting:capable?.state==='unavailable'?g.unavailable:capable?.state==='ready'?g.ready:''
  return <TutorBridge.Provider value={{active,owned:consent,ready:readyHome,register,silent,
    assessmentReady:active&&session.workspace==='diagnostics',
    startGuided:()=>{if(!consent&&!busy)activate(true)},startSilent:independent,
    enroll:registration=>send('enroll','',undefined,registration)}}>
    <div className={'tutor-layout'+(consent?' tutor-layout-open':'')}>
      <section className="tutor-shell" aria-label={t.title}>
        <h2><MessageCircle size={21}/>{t.title}</h2>
        <div className="tutor-shell-actions">
          <small>{t.modelStatus} · {capable?.model_name&&capable.model_name+' · '}
            {capable?.state==='ready'?g.ready:capable?.state==='starting'?g.starting:
              capable?.state==='unavailable'?g.unavailable:t.standby}</small>
          <small>{t.voiceStatus} · {capable?.voice_provider==='fast'?t.windowsVoice:
            capable?.voice_provider==='omnivoice'?teacherText[ui].name:capable?.voice?
            t.neuralVoice:capable?.voice_enabled===false?t.textOnly:capable?t.missingVoice:t.wait}
            {capable?.teacher_runtime&&capable.voice&&' · '+capable.teacher_runtime.device+' · '+teacherText[ui][capable.teacher_runtime.phase]}</small>
          <small>{t.micStatus} · {capable?.microphone?g.ready:capable?.microphone_ready?t.parentPermission:
            capable?g.unavailable:t.wait}</small>
        </div>
        {!consent?<div className="tutor-shell-actions">
          <button type="button" className="button tutor-activate" onClick={()=>activate()}>{t.activate}</button>
          <label><input type="checkbox" checked={audio} onChange={event=>setAudio(event.target.checked)}/>{t.voice}</label>
          {session.turns.length>0&&<button type="button" onClick={()=>archive(!showArchive)}>{t.summary}</button>}
        </div>:<>
          {session.objective&&<p className="tutor-goal"><strong>{t.focus}</strong> · {session.objective}</p>}
          <p role="status">{lastStatus}</p>
          <Voice session/>
        </>}
        {(consent||showArchive)&&<div ref={log} className="tutor-transcript" aria-live="polite">
          {session.turns.map(turn=><div key={turn.id}>{turn.question&&<p className="tutor-learner">{turn.question}</p>}
            <p lang={turn.language}>{turn.reply}</p>
            {(turn.mode==='local'||turn.mode==='local_grounded'||turn.mode==='fallback')&&
              <small data-mode={turn.mode}>{turn.mode==='fallback'?t.fallback:t.local}</small>}
          </div>)}
        </div>}
        {error&&<p role="alert">{offered?t.ack:t.offline}</p>}
        {consent&&<div className="tutor-shell-actions">
          {(offered||session.status==='paused')&&<button className="button tutor-ready" disabled={!!busy}
            onClick={()=>void send('ready')}>{offered?t.ready:t.resume}</button>}
          {active&&<button type="button" onClick={()=>{interrupt();setHands(false);void send('pause')}} disabled={!!busy}><Pause size={15}/>{t.pause}</button>}
          {session.session&&session.status!=='complete'&&<button type="button" className="tutor-finish" disabled={!!busy}
            onClick={()=>{if(window.confirm(t.confirm)){interrupt();setHands(false);void send('finish')}}}>{t.finish}</button>}
          <button type="button" onClick={independent}>{t.independent}</button>
          <button type="button" onClick={()=>{request.current?.abort();stopCapture();interrupt();setHands(false)}}><Square size={15}/>{t.interrupt}</button>
          {session.status==='complete'&&<button type="button" className="button tutor-activate" onClick={()=>activate()}>{t.activate}</button>}
        </div>}
        {live&&<>
          <div className="tutor-shell-actions">
            <label><input type="checkbox" checked={hands} disabled={muted||!capable?.microphone||!voice.enabled}
              onChange={event=>setHands(event.target.checked)}/>{t.hands}</label>
            <button type="button" onClick={()=>{setMuted(!muted);if(!muted)setHands(false)}}>{muted?t.unmute:t.mute}</button>
          </div>
          {!muted&&<Speech insert={converse} disabled={!!busy} conversationalAuto={hands}
            autoTurn={hands&&capable?.microphone&&!busy&&voice.enabled&&voice.waiting&&voice.phase==='ended'?voice.completed:undefined}
            onCancel={()=>setHands(false)}/>}
          <form onSubmit={event=>{event.preventDefault();converse(text)}}>
            <textarea rows={2} maxLength={360} aria-label={t.ask} placeholder={t.ask} value={text} onChange={event=>setText(event.target.value)}/>
            <button className="button" disabled={!!busy||!text.trim()}><Send size={16}/></button>
          </form>
          <small>{t.type}</small>
        </>}
        {active&&<>
          {!!activity&&page!=='diagnostics'&&<div className="tutor-shell-actions">
            {([['progressive_hint',t.hint],['change_teaching_strategy',t.other],['request_visualization',t.visual]] as const).map(([intent,label])=>
              <button type="button" disabled={!!busy} key={intent} onClick={()=>void send('question',copy[explain][
                intent==='progressive_hint'?'hint':intent==='request_visualization'?'visual':'other'],intent)}>{label}</button>)}
          </div>}
          {reply?.visual&&<div className="tutor-visual"><Visual command={reply.visual} lang={reply.language??explain}/></div>}
          {reply?.suggestion&&<button type="button" onClick={suggested}>{t[reply.suggestion]}</button>}
          {page!=='diagnostics'&&<details><summary>{t.pick}</summary><div className="tutor-shell-actions">
            {(['learning','academy','lab','homework'] as const).filter(destination=>destination!==page).map(destination=>
              <button type="button" key={destination} onClick={()=>open(destination)}>{t[destination]}</button>)}
          </div></details>}
        </>}
        {lastTurn?.kind==='finish'&&consent&&<small>{t.summary}</small>}
      </section>
      <div className="tutor-workspace" key={refresh}>{children}</div>
    </div>
  </TutorBridge.Provider>
}
