import {useEffect,useRef,useState} from 'react'
import {Mic,Square} from 'lucide-react'
import {beginCapture,finishCapture,transcribing} from './Voice'
import {languages,usePrefs,type Lang} from './i18n/preferences'
import {speechText} from './i18n/speech'
import './speech.css'

type Phase='idle'|'opening'|'recording'|'waiting'|'preview'|'error'
type Access={ready:boolean;allowed:boolean}
let active:(()=>void)|undefined
async function access():Promise<Access>{
  const r=await fetch('/api/speech',{cache:'no-store'})
  if(!r.ok)throw Error()
  return r.json()
}

// Use a bounded mono PCM payload, never a container or filename supplied by the learner.
async function pcm(blob:Blob){
  const audio=new OfflineAudioContext(1,1,16000)
  const decoded=await audio.decodeAudioData(await blob.arrayBuffer())
  const samples=decoded.getChannelData(0).subarray(0,400000)
  return Int16Array.from(samples,s=>Math.round(Math.max(-1,Math.min(1,s))*32767))
}

export function Speech({insert,disabled,math=false,options,autoTurn,onCancel,previewNote,confirmLabel,conversationalAuto=false}:{
  insert:(s:string)=>void;disabled:boolean;math?:boolean;options?:string[];autoTurn?:number;
  onCancel?:()=>void;previewNote?:string;confirmLabel?:string;conversationalAuto?:boolean
}){
  const {ui,learn}=usePrefs(),t=speechText[ui]
  const [permission,setPermission]=useState<Access>()
  const [lang,change]=useState<string>(learn)
  const [phase,set]=useState<Phase>('idle')
  const [heard,original]=useState('')
  const [value,edit]=useState('')
  const [detected,detectedAs]=useState<Lang>(learn)
  const ref=useRef<{abort:AbortController;rec?:MediaRecorder;timer?:number;cancel:()=>void}|undefined>(undefined)
  const lastTurn=useRef(0)
  function clear(turn:'idle'|'unavailable'|'interrupted'='idle'){
    const job=ref.current
    if(!job)return
    ref.current=undefined
    finishCapture(job.cancel,turn)
    job.abort.abort()
    window.clearTimeout(job.timer)
    if(job.rec){
      job.rec.onstop=null
      if(job.rec.state!=='inactive')job.rec.stop()
      job.rec.stream.getTracks().forEach(x=>x.stop())
    }
    if(active===job.cancel)active=undefined
  }
  function cancel(){clear('interrupted');original('');edit('');set('idle')}
  useEffect(()=>{
    let mounted=true
    const refresh=async()=>{
      const p=await access().catch(()=>({ready:false,allowed:false}))
      if(!mounted)return
      setPermission(p)
      if(!p.allowed||!p.ready)cancel()
    }
    void refresh()
    window.addEventListener('mt-mic',refresh)
    window.addEventListener('focus',refresh)
    const visibility=()=>{if(document.hidden)cancel()}
    document.addEventListener('visibilitychange',visibility)
    const channel=new BroadcastChannel('mt-mic')
    channel.onmessage=refresh
    return ()=>{mounted=false;clear();channel.close();window.removeEventListener('mt-mic',refresh);window.removeEventListener('focus',refresh);document.removeEventListener('visibilitychange',visibility)}
  },[])
  useEffect(()=>{if(disabled)cancel()},[disabled])
  useEffect(()=>{
    if(!autoTurn||lastTurn.current===autoTurn||!permission?.allowed||!permission.ready||disabled||
      !navigator.mediaDevices?.getUserMedia||!window.MediaRecorder||document.hidden||phase!=='idle')return
    lastTurn.current=autoTurn
    void record(true)
  },[autoTurn,permission,disabled,phase])
  async function record(automatic=false){
    active?.()
    beginCapture(cancel)
    active=cancel
    const abort=new AbortController(),signal=abort.signal
    ref.current={abort,cancel}
    set('opening')
    const fail=()=>{if(!signal.aborted){clear('unavailable');set('error')}}
    try{
      const p=await access()
      if(signal.aborted)return
      if(!p.allowed||!p.ready)throw Error()
      // Other tabs check the same lock before starting or resuming audio.
      if(navigator.locks)await new Promise<void>((ready,reject)=>{
        void navigator.locks.request('mt-mic',{signal},()=>new Promise<void>(release=>{
          signal.addEventListener('abort',()=>release(),{once:true})
          ready()
        })).catch(reject)
      })
      await new Promise(resolve=>window.setTimeout(resolve,150))
      if(signal.aborted)return
      const stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true},video:false})
      const release=()=>stream.getTracks().forEach(track=>track.stop())
      if(signal.aborted){release();return}
      signal.addEventListener('abort',release,{once:true})
      const rec=new MediaRecorder(stream)
      ref.current.rec=rec
      const chunks:Blob[]=[]
      rec.ondataavailable=e=>{if(!signal.aborted)chunks.push(e.data)}
      rec.onerror=fail
      rec.onstop=async()=>{
        release()
        if(signal.aborted)return
        window.clearTimeout(ref.current?.timer)
        set('waiting')
        transcribing()
        try{
          const body=await pcm(new Blob(chunks,{type:rec.mimeType}))
          chunks.length=0
          const r=await fetch('/api/speech?language='+lang,{method:'POST',headers:{'Content-Type':'application/octet-stream'},body,signal})
          if(!r.ok)throw Error()
          const data=await r.json()
          if(signal.aborted)return
          clear()
          if(automatic&&conversationalAuto&&!math&&typeof data.text==='string'&&data.text.trim()&&data.text.length<=360){
            set('idle');insert(data.text.trim());return
          }
          original(data.text);edit(math&&data.math?data.math:data.text);detectedAs(data.language);set('preview')
        }catch{fail()}
      }
      rec.start()
      if(automatic){
        const context=new AudioContext(), analyser=context.createAnalyser()
        context.createMediaStreamSource(stream).connect(analyser)
        const signalData=new Float32Array(analyser.fftSize)
        let last=0
        const began=performance.now()
        const clock=window.setInterval(()=>{
          if(rec.state!=='recording')return
          analyser.getFloatTimeDomainData(signalData)
          const energy=Math.sqrt(signalData.reduce((sum,v)=>sum+v*v,0)/signalData.length)
          if(energy>.018)last=performance.now()
          else if(last&&performance.now()-last>1250)rec.stop()
          else if(!last&&performance.now()-began>12000){cancel();onCancel?.()}
        },80)
        signal.addEventListener('abort',()=>{window.clearInterval(clock);void context.close().catch(()=>{})},{once:true})
      }
      ref.current.timer=window.setTimeout(()=>{if(rec.state==='recording')rec.stop()},25000)
      set('recording')
    }catch{fail()}
  }
  if(!permission)return null
  if(!permission.allowed)return <small>{t.off}</small>
  if(!permission.ready||!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)return <small>{t.unavailable}</small>
  const idle=phase==='idle'||phase==='error'
  const choice=options?.find(o=>o.trim().toLowerCase()===value.trim().toLowerCase())
  const valid=value.trim()&&value.length<=(math?96:360)&&(!options?.length||choice)
  return <div className="speech">
    <div role="status">{phase==='recording'?t.listening:phase==='waiting'?t.wait:phase==='error'?t.unavailable:''}</div>
    {idle?<><select aria-label={t.language} value={lang} disabled={disabled} onChange={e=>change(e.target.value)}>
      <option value="auto">{t.auto}</option>{Object.entries(languages).map(([k,v])=><option key={k} value={k}>{v}</option>)}
    </select><button type="button" disabled={disabled} onClick={()=>void record()}><Mic size={17}/>{t.record}</button></>:<>
      {phase==='recording'&&<button type="button" onClick={()=>ref.current?.rec?.stop()}><Square size={16}/>{t.stop}</button>}
      {phase==='preview'&&<>
        <small>{t.heard} · {languages[detected]} · {heard}</small>
        <label>{t.preview}<textarea rows={2} lang={detected} value={value} onChange={e=>edit(e.target.value)}/></label>
        <small>{options?.length&&!choice?t.replace:previewNote??t.note}</small>
        <button type="button" className="confirm-speech" disabled={!valid||disabled} onClick={()=>{const confirmed=choice||value.trim();cancel();insert(confirmed)}}>{confirmLabel??t.confirm}</button>
      </>}
      <button type="button" onClick={()=>{cancel();onCancel?.()}}>{t.cancel}</button>
    </>}
  </div>
}
