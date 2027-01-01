import {useEffect,useState} from 'react'
import {ClipboardList,Download,ShieldCheck} from 'lucide-react'
import {languages,localDate,usePrefs,type Lang} from './i18n/preferences'
import {homeworkText} from './i18n/homework'
import {tutorText} from './i18n/tutor'
import type {View} from './KnowledgeMap'
import './homework.css'
import {useTutorActivity} from './TutorBridge'
import tutorCopy from './i18n/tutorSession.json'

type Assignment={id:string;created:string;length:number;marked:number;language:Lang;skills:string[]}
type Assistance='unknown'|'reported'|'none'
type Mark={number:number;answer:string;assistance:Assistance;correct?:number}
type Question={number:number;prompt:string;options:string[];board:boolean;mark?:Mark}

export function Homework(){
  const {ui,learn}=usePrefs(),t=homeworkText[ui],auth=tutorText[ui]
  const [history,setHistory]=useState<Assignment[]>([])
  const [graph,setGraph]=useState<View>()
  const [password,setPassword]=useState('')
  const [parent,authorize]=useState(false)
  const [manual,setManual]=useState(false)
  const [skills,selectSkills]=useState<string[]>([])
  const [length,setLength]=useState(6)
  const [level,setLevel]=useState(0)
  const [language,setLanguage]=useState<Lang>(learn)
  const [monochrome,setMonochrome]=useState(true)
  const [includeName,setName]=useState(false)
  const [selected,selectAssignment]=useState('')
  const [questions,setQuestions]=useState<Question[]>([])
  const [draft,setDraft]=useState<Record<number,Mark>>({})
  const [busy,setBusy]=useState(false)
  const [status,setStatus]=useState('')
  const [discuss,setDiscuss]=useState('')
  const [taskNumber,setTaskNumber]=useState(1)
  const worksheet=history.find(row=>row.id===discuss)
  const sessionTutor=useTutorActivity('homework',worksheet?`${discuss}:${taskNumber}`:'',worksheet?
    {assignment:discuss,task_number:taskNumber}:{})
  async function request(path:string,body?:object,protectedRequest=false){
    const headers:Record<string,string>={}
    if(body)headers['Content-Type']='application/json'
    if(protectedRequest)headers['X-Parent-Key']=password.trim()
    const response=await fetch(path,{method:body?'POST':'GET',headers,cache:'no-store',
      body:body?JSON.stringify(body):undefined})
    if(!response.ok)throw Error()
    return response
  }
  async function activity(work:()=>Promise<void>){
    setBusy(true);setStatus('')
    try{await work()}catch{setStatus(t.error)}
    finally{setBusy(false)}
  }
  async function refresh(){
    setHistory(await (await request('/api/homework')).json())
  }
  useEffect(()=>{
    void refresh().catch(()=>setStatus(t.error))
    void fetch('/api/knowledge').then(r=>r.ok?r.json():undefined).then(setGraph).catch(()=>{})
  },[])
  const names=new Map(graph?.curriculum.competencies.map(s=>[s.id,s.labels[ui]])??[])
  const available=new Set([...(graph?.generated??[]),'knight','rook','backward','method'])
  function update(q:Question,changes:Partial<Mark>){
    setDraft(old=>{
      const current=old[q.number]??q.mark??{number:q.number,answer:'',assistance:'unknown'}
      return {...old,[q.number]:{number:q.number,answer:changes.answer??current.answer,
        assistance:changes.assistance??current.assistance}}
    })
  }
  async function download(row:Assignment,key:boolean){
    const response=await request('/api/homework/'+row.id+'/pdf'+(key?'?key=true':''),undefined,key)
    const url=URL.createObjectURL(await response.blob())
    const link=document.createElement('a')
    link.href=url;link.download='homework-'+row.id.slice(0,8)+(key?'-key':'')+'.pdf'
    link.click()
    window.setTimeout(()=>URL.revokeObjectURL(url),2000)
  }
  return <section className="homework">
    <article><h2><ClipboardList size={23}/>{t.createTitle}</h2>
      <form className="hw-create" onSubmit={e=>{e.preventDefault();void activity(async()=>{
        await request('/api/homework',{mode:manual?'manual':'auto',skills:manual?skills:[],length,level,language,
          monochrome,include_name:parent&&includeName},manual||parent&&includeName)
        await refresh();setStatus(t.ready)
      })}}>
        <fieldset disabled={busy}>
          <div className="hw-grid">
            <label>{t.createTitle}<select value={manual?'manual':'auto'} onChange={e=>setManual(e.target.value==='manual')}>
              <option value="auto">{t.auto}</option>{parent&&<option value="manual">{t.manual}</option>}
            </select></label>
            <label>{t.length}<input type="number" min={2} max={24} required value={length} onChange={e=>setLength(Number(e.target.value))}/></label>
            <label>{t.level}<select value={level} onChange={e=>setLevel(Number(e.target.value))}>
              {[0,1,2,3].map(n=><option key={n} value={n}>{n||t.adaptive}</option>)}
            </select></label>
            <label>{t.language}<select value={language} onChange={e=>setLanguage(e.target.value as Lang)}>
              {Object.entries(languages).map(([id,label])=><option key={id} value={id}>{label}</option>)}
            </select></label>
          </div>
          {manual&&<label className="hw-skills">{t.skills} · {t.select}
            <select multiple size={6} value={skills} onChange={e=>selectSkills(Array.from(e.target.selectedOptions,o=>o.value))}>
              {[...names].filter(([id])=>available.has(id)).map(([id,label])=><option key={id} value={id}>{label}</option>)}
            </select></label>}
          <div className="hw-checks">
            <label><input type="checkbox" checked={monochrome} onChange={e=>setMonochrome(e.target.checked)}/>{t.mono}</label>
            {parent&&<label><input type="checkbox" checked={includeName} onChange={e=>setName(e.target.checked)}/>{t.name}</label>}
          </div>
          <button className="button" disabled={manual&&!skills.length}>{t.create}</button>
        </fieldset>
      </form>
      {status&&<p role="status">{status}</p>}
      <details className="hw-parent"><summary><ShieldCheck size={17}/>{t.parent}</summary>
        {parent?<button onClick={()=>{authorize(false);setPassword('');setManual(false);setName(false);selectAssignment('');setQuestions([]);setDraft({})}}>{auth.cancel}</button>:
        <form onSubmit={e=>{e.preventDefault();void activity(async()=>{
          await request('/api/parent/dashboard',undefined,true);authorize(true)
        })}}>
          <label>{auth.key}<input type="password" autoComplete="off" maxLength={100} required value={password}
            onChange={e=>setPassword(e.target.value)}/></label>
          <button disabled={busy}>{auth.unlock}</button>
        </form>}
      </details>
    </article>
    <article><h2>{t.history}</h2>
      {!history.length&&<p>{t.empty}</p>}
      {history.map(row=><div className="hw-record" key={row.id}>
        <div><b>{localDate(row.created,ui)} · {row.id.slice(0,8)}</b>
          <small>{row.marked}/{row.length} · {row.marked===row.length?t.complete:row.marked?t.partial:t.pending} · {languages[row.language]}</small>
          <p>{row.skills.map(id=>names.get(id)??id).join(' · ')}</p>
        </div>
        <div className="hw-actions">
          <button disabled={busy} onClick={()=>activity(()=>download(row,false))}><Download size={17}/>{t.student}</button>
          {sessionTutor.active&&<button type="button" aria-pressed={discuss===row.id}
            onClick={()=>{setDiscuss(row.id);setTaskNumber(1)}}>{tutorCopy[ui].homework}</button>}
          {parent&&<>
            <button disabled={busy} onClick={()=>activity(()=>download(row,true))}>{t.key}</button>
            <button disabled={busy} onClick={()=>activity(async()=>{
              setQuestions(await (await request('/api/homework/'+row.id+'/mark',undefined,true)).json())
              setDraft({});selectAssignment(row.id)
            })}>{t.assess}</button>
          </>}
        </div>
      </div>)}
      {sessionTutor.active&&worksheet&&<label>{tutorCopy[ui].homework}
        <select value={taskNumber} onChange={event=>setTaskNumber(Number(event.target.value))}>
          {Array.from({length:worksheet.length},(_,index)=><option key={index} value={index+1}>{index+1}</option>)}
        </select>
      </label>}
      {parent&&selected&&<form className="hw-assess" onSubmit={e=>{e.preventDefault();void activity(async()=>{
        setQuestions(await (await request('/api/homework/'+selected+'/mark',{marks:Object.values(draft)},true)).json())
        setDraft({});await refresh()
      })}}>
        <h3>{t.assess} · {selected.slice(0,8)}</h3><p>{t.paper}</p>
        {questions.map(q=>{
          const value=draft[q.number]??q.mark
          return <fieldset key={q.number} disabled={busy}>
            <legend>{q.number}. {q.prompt}</legend>
            {q.board&&<small>{t.route}</small>}
            <label>{t.answer}{q.options.length?
              <select value={value?.answer??''} onChange={e=>update(q,{answer:e.target.value})}>
                <option value="">—</option>{q.options.map(option=><option key={option}>{option}</option>)}</select>:
              <input maxLength={180} placeholder={t.blank} value={value?.answer??''} onChange={e=>update(q,{answer:e.target.value})}/>}</label>
            <label>{t.assistance}<select value={value?.assistance??'unknown'} onChange={e=>update(q,{assistance:e.target.value as Assistance})}>
              {(['unknown','reported','none'] as const).map(x=><option key={x} value={x}>{t[x]}</option>)}
            </select></label>
            <label><input type="checkbox" checked={!!draft[q.number]} onChange={e=>{
              if(e.target.checked)update(q,{})
              else setDraft(old=>Object.fromEntries(Object.entries(old).filter(([n])=>Number(n)!==q.number)))
            }}/>{t.include}</label>
            {q.mark&&<strong>{q.mark.correct?t.correct:t.review}</strong>}
          </fieldset>
        })}
        <button className="button" disabled={busy||!Object.keys(draft).length}>{t.save}</button>
      </form>}
    </article>
  </section>
}
