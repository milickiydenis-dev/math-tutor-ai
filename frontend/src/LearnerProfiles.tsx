import {useRef,useState} from 'react'
import {UserRound} from 'lucide-react'
import {usePrefs,shell} from './i18n/preferences'
import {tutorText} from './i18n/tutor'
import copy from './i18n/learnerProfiles.json'
import {learnerName,followProfile} from './learner'

type Roster={profiles:Record<string,string>;active:string;selected:string;name:string;age:number|null;school_year:number|null}

export function LearnerProfiles(){
  const {ui}=usePrefs(),t=copy[ui],auth=tutorText[ui]
  const dialog=useRef<HTMLDialogElement>(null)
  const [roster,setRoster]=useState<Roster>()
  const [key,setKey]=useState('')
  const [name,setName]=useState('')
  const [fresh,setFresh]=useState('')
  const [age,setAge]=useState('')
  const [school,setSchool]=useState('')
  const [busy,working]=useState(false)
  const [error,setError]=useState(false)
  async function request(path:string,body?:object){
    const response=await fetch('/api/parent/'+path,{method:body?'POST':'GET',cache:'no-store',
      headers:{'X-Parent-Key':key.trim(),'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined})
    if(!response.ok)throw Error()
    return response.json()
  }
  async function run(work:()=>Promise<void>){
    working(true);setError(false)
    try{await work()}catch{setError(true)}
    finally{working(false)}
  }
  async function select(id?:string){
    const data:Roster=await request('profiles'+(id?'?profile='+encodeURIComponent(id):''))
    setRoster(data);setName(data.name);setAge(data.age?String(data.age):'');setSchool(data.school_year?String(data.school_year):'')
  }
  async function change(body:object){
    followProfile(await request('profile',body))
  }
  return <section className="panel learner-profiles" aria-label={t.heading}>
    <strong><UserRound size={18}/>{learnerName||t.default}</strong>
    <button type="button" className="learner-manage" onClick={()=>dialog.current?.showModal()}>{t.manage}</button>
    <dialog ref={dialog} onClose={()=>{setKey('');setRoster(undefined);setError(false);setFresh('')}} aria-label={t.heading}>
      <div className="dialog-heading"><h2>{t.heading}</h2><button onClick={()=>dialog.current?.close()}>{shell[ui].done}</button></div>
      {!roster?<form onSubmit={event=>{event.preventDefault();void run(()=>select())}}>
        <label>{auth.key}<input type="password" autoComplete="off" required maxLength={128}
          value={key} onChange={event=>setKey(event.target.value)}/></label>
        <button className="button" disabled={busy}>{auth.unlock}</button>
      </form>:<>
        <label>{t.heading}<select disabled={busy} value={roster.selected}
          onChange={event=>{const id=event.target.value;void run(()=>select(id))}}>
          {Object.entries(roster.profiles).map(([id,label])=><option key={id} value={id}>{label||t.default}</option>)}
        </select></label>
        <button type="button" disabled={busy||roster.active===roster.selected}
          onClick={()=>run(()=>change({action:'switch',profile:roster.selected}))}>{t.switch}</button>
        <form onSubmit={event=>{event.preventDefault();void run(()=>change({action:'edit',profile:roster.selected,
          name,age:age?Number(age):null,school_year:school?Number(school):null}))}}>
          <label>{t.name}<input required maxLength={40} value={name} onChange={event=>setName(event.target.value)}/></label>
          <label>{t.age}<input type="number" min={5} max={19} value={age} onChange={event=>setAge(event.target.value)}/></label>
          <label>{t.school}<input type="number" min={1} max={13} value={school} onChange={event=>setSchool(event.target.value)}/></label>
          <button disabled={busy}>{t.save}</button>
        </form>
        <form className="learner-create" onSubmit={event=>{event.preventDefault();void run(()=>change({action:'create',name:fresh}))}}>
          <label>{t.create}<input required maxLength={40} value={fresh} onChange={event=>setFresh(event.target.value)}/></label>
          <button className="button" disabled={busy}>{t.create}</button>
        </form>
        {roster.active===roster.selected&&<button type="button" disabled={busy} onClick={()=>{
          if(!window.confirm(t.confirm))return
          void run(async()=>{
            await request('profile',{action:'assessment'})
            sessionStorage.setItem('mt.new-assessment','yes')
            dialog.current?.close()
            location.hash='#diagnostics'
          })
        }}>{t.newAssessment}</button>}
      </>}
      {error&&<p role="alert">{t.error}</p>}
    </dialog>
  </section>
}

