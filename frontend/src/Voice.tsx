import {useEffect,useState,useSyncExternalStore} from 'react'
import {conversationText} from './i18n/conversation'
import {Volume2,Pause,Play,Square,RotateCcw} from 'lucide-react'
import {usePrefs,type Lang} from './i18n/preferences'
import {voiceText} from './i18n/voice'
import './voice.css'
import {learnerId} from './learner'
import type {TeacherSettings} from './TeacherVoice'
import teacherText from './i18n/teacher.json'

type Phase='idle'|'busy'|'playing'|'paused'|'error'|'ended'
type Turn='idle'|'listening'|'transcribing'|'thinking'|'speaking'|'interrupted'|'unavailable'
const channel=new BroadcastChannel('mt-voice')
let capture:(()=>void)|undefined
let generation:AbortController|undefined
channel.onmessage=e=>{
  if(e.data==='profile'){clearVoice();window.dispatchEvent(new Event('mt-profile'))}
  if(e.data==='capture'){interrupt();capture?.()}
}
const player=new Audio()
const listeners=new Set<()=>void>()
const subscribe=(f:()=>void)=>{listeners.add(f);return ()=>{listeners.delete(f)}}
function savedVoice(){
  try{return localStorage.getItem(learnerId==='default'?'mt.voice':'mt.voice.'+learnerId)==='yes'}catch{return false}
}
let state={enabled:savedVoice(),phase:'idle' as Phase,
  volume:.85,speed:1,available:false,preview:false,turn:'idle' as Turn,completed:0,waiting:false}
function update(fields:Partial<typeof state>){
  state={...state,...fields}
  listeners.forEach(f=>f())
}
let ids:string[]=[]
let job:AbortController|undefined
let stepJob:AbortController|undefined
let url=''
const cache=new Map<string,{blob:Blob;question:boolean}>()

function release(){
  player.onended=player.onerror=null
  player.pause()
  player.removeAttribute('src')
  if(url)URL.revokeObjectURL(url)
  url=''
}
export function stopVoice(){
  stepJob?.abort()
  job?.abort()
  release()
  if(state.preview)cache.clear()
  update({phase:'idle',turn:'idle',preview:false,waiting:false})
}
export function interrupt(){
  generation?.abort()
  generation=undefined
  stopVoice()
  update({turn:'interrupted'})
}
export function stopCapture(){capture?.()}
export function beginQuestion(abort:AbortController){
  capture?.()
  clearVoice()
  generation=abort
  update({turn:'thinking'})
}
export function finishQuestion(abort:AbortController,failed=false){
  if(generation!==abort)return
  generation=undefined
  if(failed)update({turn:'unavailable'})
  else if(state.turn==='thinking')update({turn:'idle'})
}
export function beginCapture(cancel:()=>void){
  interrupt()
  capture?.()
  capture=cancel
  channel.postMessage('capture')
  update({turn:'listening'})
}
export function transcribing(){update({turn:'transcribing'})}
export function finishCapture(cancel:()=>void,turn:Turn){
  if(capture===cancel){capture=undefined;update({turn})}
}
export function clearVoice(){
  stopVoice()
  ids=[]
  cache.clear()
  update({available:false})
}
async function clip(id:string,signal:AbortSignal){
  const hit=cache.get(id)
  if(hit)return hit
  const response=await fetch('/api/voice/clip?token='+encodeURIComponent(id),{method:'POST',signal,cache:'no-store'})
  if(!response.ok)throw Error()
  const clip={blob:await response.blob(),question:response.headers.get('X-Tutor-Question')==='1'}
  if(!signal.aborted)cache.set(id,clip)
  return clip
}
async function resume(){
  const current=url
  try{
    if(capture||(await navigator.locks?.query())?.held?.some(l=>l.name==='mt-mic')){
      stopVoice();return
    }
    if(current!==url||!url)return
    await player.play()
    if(url===current)update({phase:'playing',turn:'speaking'})
  }catch{if(url&&url===current)update({phase:'paused'})}
}
export function stopPreview(){
  if(state.preview)stopVoice()
}
export function resumePreview(){
  if(state.preview&&state.phase==='paused')void resume()
}
export async function previewTeacher(parentKey:string,language:Lang,teacher?:TeacherSettings){
  if(capture||generation)return
  stopVoice()
  const signal=(stepJob=new AbortController()).signal
  update({preview:true,phase:'busy'})
  try{
    const r=await fetch('/api/parent/models',{method:'POST',signal,cache:'no-store',
      headers:{'Content-Type':'application/json','X-Parent-Key':parentKey},
      body:JSON.stringify({action:'tts_preview',preview_language:language,teacher})})
    if(!r.ok)throw Error()
    const {clips}=await r.json()
    if(!clips?.length)throw Error()
    if(!signal.aborted)playClips(clips,true,teacher?.rate)
  }catch{if(!signal.aborted)update({phase:'error'})}
}
function play(){playClips(ids.slice(),false)}
function playClips(list:string[],preview:boolean,previewRate=1){
  if(capture||generation?.signal.aborted)return
  stopVoice()
  if(!list.length)return
  update({preview})
  const signal=(job=new AbortController()).signal
  let ahead:ReturnType<typeof clip>|undefined
  const fail=()=>{if(!signal.aborted){stopVoice();update({phase:'error',preview})}}
  async function next(i:number,question=false){
    if(signal.aborted)return
    release()
    if(question||i>=list.length){
      // A teacher sample must never trigger the hands-free next turn.
      if(preview)stopVoice()
      else update({phase:'ended',turn:'idle',completed:state.completed+1,waiting:question})
      return
    }
    update({phase:'busy',turn:'idle'})
    try{
      const data=await (ahead??clip(list[i],signal))
      if(signal.aborted)return
      url=URL.createObjectURL(data.blob)
      player.src=url
      player.volume=state.volume
      player.playbackRate=preview?previewRate:state.speed
      player.onerror=fail
      player.onended=()=>void next(i+1,data.question)
      await resume()
      if(!signal.aborted&&!data.question&&i+1<list.length){
        ahead=clip(list[i+1],signal)
        void ahead.catch(()=>{})
      }
    }catch{fail()}
  }
  void next(0)
}
export function queueVoice(tokens?:string[]){
  if(!listeners.size||capture)return
  clearVoice()
  ids=tokens??[]
  update({available:ids.length>0})
  if(state.enabled){
    if(ids.length)play()
    else update({phase:'error'})
  }
}
export function useVoiceState(){
  return useSyncExternalStore(subscribe,()=>state)
}

export function enableSessionVoice(enabled:boolean){
  update({enabled})
  if(!enabled){stopVoice();return}
  if(player.src)return
  // Prime the same media element inside the explicit user gesture.
  const primer='data:audio/wav;base64,UklGRiwAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQgAAACAgICAgICAgA=='
  player.src=primer
  void player.play().then(()=>{if(player.src===primer){player.pause();player.removeAttribute('src')}}).catch(()=>{})
}
export async function voiceStep(kind:string,language:Lang,step:string){
  if(capture||generation)return
  clearVoice()
  if(!state.enabled)return
  const signal=(stepJob=new AbortController()).signal
  try{
    const r=await fetch('/api/voice/visual?'+new URLSearchParams({kind,language,step}),{signal,cache:'no-store'})
    if(!r.ok)throw Error()
    const clips=await r.json()
    if(!signal.aborted)queueVoice(clips)
  }catch{if(!signal.aborted)update({phase:'error'})}
}
export function Voice({session=false}:{session?:boolean}={}){
  const {ui}=usePrefs(),t=voiceText[ui]
  const {enabled,phase,volume,speed,available,turn,waiting}=useSyncExternalStore(subscribe,()=>state)
  const [allowed,allow]=useState(true)
  useEffect(()=>{
    const refresh=()=>fetch('/api/voice/profile',{cache:'no-store'}).then(r=>r.json()).then(p=>allow(p.enabled)).catch(()=>allow(false))
    void refresh()
    window.addEventListener('mt-profile',refresh)
    return ()=>window.removeEventListener('mt-profile',refresh)
  },[])
  useEffect(()=>{if(!session)update({enabled:savedVoice()});return clearVoice},[session])
  if(!allowed)return <small>{conversationText[ui].off}</small>
  const active=phase==='busy'||phase==='playing'||phase==='paused'
  const recording=turn==='listening'||turn==='transcribing'
  return <section className="voice" aria-label={t.provider}>
    <label><Volume2 size={18}/>{t.enable}<input type="checkbox" checked={enabled} onChange={e=>{
      const on=e.target.checked
      try{localStorage.setItem(learnerId==='default'?'mt.voice':'mt.voice.'+learnerId,on?'yes':'no')}catch{/* session only */}
      update({enabled:on})
      if(on)play();else stopVoice()
    }}/></label>
    {enabled&&<>
      <div>
        {phase==='playing'?<button onClick={()=>{player.pause();update({phase:'paused',turn:'idle'})}}><Pause size={15}/>{t.pause}</button>:
          <button disabled={recording||!available||phase==='busy'} onClick={()=>phase==='paused'?void resume():play()}><Play size={15}/>{phase==='paused'?t.resume:t.play}</button>}
        <button disabled={recording||!available} onClick={play}><RotateCcw size={15}/>{t.replay}</button>
        <button disabled={!active} onClick={interrupt}><Square size={15}/>{t.stop}</button>
      </div>
      <label>{t.volume}<input type="range" min="0" max="1" step=".05" value={volume} onChange={e=>update({volume:player.volume=+e.target.value})}/></label>
      <label>{t.speed} {speed.toFixed(1)}×<input type="range" min=".7" max="1.4" step=".1" value={speed} onChange={e=>update({speed:player.playbackRate=+e.target.value})}/></label>
      <small role="status">{phase==='busy'?t.busy:phase==='error'?t.error:waiting?teacherText[ui].waiting:conversationText[ui][turn]}</small>
    </>}
  </section>
}
