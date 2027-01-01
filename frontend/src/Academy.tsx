import {useEffect,useRef,useState} from 'react'
import {ArrowRight,ArrowUpRight,Check,Compass,Grid3X3,Lightbulb,MoveRight,RefreshCw,Route,ScanEye,Shapes,Split,Undo2,Waypoints,BrainCircuit,Layers,RotateCw,FlipHorizontal2} from 'lucide-react'
import {usePrefs,shell} from './i18n/preferences'
import {academyText} from './i18n/academy'
import {tutorText} from './i18n/tutor'
import puzzles from './i18n/puzzles.json'
import {Figure} from './visual/Visual'
import {ExerciseFigure,type ExerciseSpec} from './visual/ExerciseFigure'
import {control,type Action} from './visual/protocol'
import {Voice,queueVoice,clearVoice} from './Voice'
import './academy.css'
import {useTutorActivity} from './TutorBridge'

type Skill=keyof typeof puzzles.en
type Plan={skill:Skill;levels:Record<Skill,number>;independent:Record<Skill,number>}
type Data={n:number;piece:string;edges:number[][];walls:number[];targets:number[];start:number;
 source:number[];values:number[];visual?:Action;pairs:number[][];options:number[];
 prompts?:Record<'ru'|'en'|'de',string>; choices?:string[]; numeric?:boolean; figure?:ExerciseSpec}
type Puzzle={skill:Skill;seed:number;level:number;data:Data;hints:number;highlight?:number[];minimum?:number;
 message?:string;mode?:string;voice?:string[];correct?:boolean;independent?:boolean;example?:number[][]}
const icons={knight:Waypoints,rook:Grid3X3,backward:Compass,method:Split,optimize:Route,
 pattern:Layers,eliminate:ScanEye,cases:Shapes,turn:RotateCw,mirror:FlipHorizontal2,
 branch:Split,robust:Compass,cover:Grid3X3,hypothesis:ScanEye,tile:Layers,net:Shapes}
const skills=Object.keys(icons) as Skill[]
const range=(n:number)=>Array.from({length:n},(_,i)=>i)
const coord=(n:number,i:number)=>String.fromCharCode(97+i%n)+(n-Math.floor(i/n))
async function recommend():Promise<Plan>{
 const r=await fetch('/api/academy',{cache:'no-store'})
 if(!r.ok)throw Error()
 return r.json()
}
export function AcademyLink(){
 const [plan,set]=useState<Plan>()
 const {ui,learn}=usePrefs()
 useEffect(()=>{void recommend().then(set).catch(()=>{})},[])
 return plan?<a className="academy-link" href="#academy"><BrainCircuit size={20}/>{academyText[ui].recommended} · {puzzles[learn][plan.skill][0]}<ArrowUpRight size={17}/></a>:null
}

export function Academy(){
 const {ui,learn,explain}=usePrefs(),t=academyText[ui],teacher=tutorText[ui]
 const [plan,setPlan]=useState<Plan>()
 const [p,set]=useState<Puzzle>()
 const [rows,change]=useState<number[][]>([[]])
 const [num,write]=useState('')
 const [query,ask]=useState('')
 const [busy,work]=useState(false),[error,fail]=useState(false)
 const pending=useRef<AbortController|null>(null)
 const current=rows.at(-1)!
 const sessionTutor=useTutorActivity('academy',p?`${p.seed}:${p.correct}`:'',
   p?{skill:p.skill,level:p.level as 1|2|3,seed:p.seed}:{})
 function reset(){
   change([[]]);write('');ask('');clearVoice()
 }
 async function send(action:string,skill=p!.skill,level=p!.level){
   const abort=new AbortController()
   pending.current?.abort();pending.current=abort
   work(true);fail(false);clearVoice()
   try{
     const r=await fetch('/api/academy',{method:'POST',signal:abort.signal,headers:{'Content-Type':'application/json'},
       body:JSON.stringify({action,skill,level,seed:action==='start'?undefined:p?.seed,
        language:action==='coach'||action==='alternative'?explain:learn,
        question:action==='coach'?query:'',entries:action==='check'?(skill==='pattern'||p?.data.numeric?[[Number(num)]]:rows):[]})})
     if(!r.ok)throw Error()
     const data:Puzzle=await r.json()
     if(abort.signal.aborted)return
     if(action==='start')reset()
     if(data.message)queueVoice(data.voice)
     if(data.mode)ask('')
     set(data)
     if(action==='check'){
       const updated=await recommend()
       if(!abort.signal.aborted)setPlan(updated)
     }
   }catch{if(!abort.signal.aborted)fail(true)}
   finally{if(!abort.signal.aborted)work(false)}
 }
 useEffect(()=>{
   let active=true
   void recommend().then(r=>{if(active){setPlan(r);void send('start',r.skill,r.levels[r.skill])}}).catch(()=>{if(active)fail(true)})
   return ()=>{active=false;pending.current?.abort()}
 },[])
 if(!p||!plan)return <p role="status">{error?t.error:teacher.busy}</p>
 const k=p.skill,d=p.data,n=d.n,lines=puzzles[learn][k]
 const board=!!d.edges,at=current.at(-1)??d.start,goal=d.targets?.at(-1)
 const done=!!p.correct,locked=busy||done
 const caption=d.prompts?.[learn]??lines[1].replace(/\{(\w+)\}/g,(_,key)=>String(d[key as keyof Data]))
 const path=(items:number[])=>[d.start,...items].map(i=>coord(n,i)).join(' → ')
 const selected=(i:number)=>current.includes(i)
 const lit=(i:number)=>!!p.highlight?.includes(i)
 function edit(a:number[][]){
   change(a);set({...p!,correct:undefined})
 }
 function pick(i:number,multi:boolean){
   edit([multi?(selected(i)?current.filter(x=>x!==i):[...current,i]):[i]])
 }
 const ready=board?at===goal&&(k!=='method'||rows.length===2):k==='pattern'||d.numeric?/^-?\d{1,5}$/.test(num):current.length>0
 const fig=d.visual&&control(null,d.visual)
 const I=icons[k]
 const mark=(i:number)=>d.targets?.includes(i)?i===goal?'★':'◆':i===d.start?'○':''
 return <section className="academy">
  <div className="ac-menu"><strong>{t.choose}</strong>
    {skills.map(id=>{const Icon=icons[id];return <button key={id} disabled={busy} aria-pressed={k===id}
      onClick={()=>send('start',id,plan.levels[id])}><Icon size={19}/><span>{puzzles[learn][id][0]}</span>
      {plan.independent[id]>0&&<small title={t.solo}>✓ {plan.independent[id]}</small>}
      {plan.skill===id&&<Compass size={17} aria-label={t.recommended}/>}</button>})}
    <a href="#learning">{t.back}<ArrowUpRight size={17}/></a>
  </div>
  <article aria-busy={busy}>
   <div className="ac-bar"><span><I size={20}/>{plan.skill===k?t.recommended:t.suggested+' '+plan.levels[k]}</span>
    <div role="group" aria-label={t.level}>{[1,2,3].map(l=><button key={l} disabled={busy}
     aria-pressed={p.level===l} onClick={()=>send('start',k,l)}>{l}</button>)}</div></div>
   <h2 lang={learn}>{lines[0]}</h2><p lang={learn}>{caption}</p>
   <div className="ac-field">
    <ExerciseFigure spec={d.figure} lang={learn}/>
    {d.numeric&&<input maxLength={5} value={num} disabled={locked} placeholder={t.answer} aria-label={t.answer} onChange={e=>write(e.target.value)}/>}
    {board&&<>
     <div className="ac-board" style={{gridTemplateColumns:'repeat('+n+',1fr)'}}>
      {range(n*n).map(i=>{
       const wall=d.walls.includes(i),legal=d.edges[at].includes(i)&&at!==goal&&current.length<64&&
        !(k==='backward'&&i===goal&&!selected(d.targets[0]))
       const name=i===goal?t.goal:d.targets.includes(i)?t.via:i===d.start?t.start:wall?t.wall:''
       return <button key={i} className={[(Math.floor(i/n)+i%n)%2?'shade':'',wall?'wall':'',
         selected(i)?'trail':'',lit(i)?'lit':'',i===at?'piece':''].join(' ')}
         aria-label={coord(n,i)+' '+name+(i===at?' '+lines[0]:'')} disabled={locked||!legal}
         onClick={()=>edit([...rows.slice(0,-1),[...current,i]])}>
         <small>{coord(n,i)}</small>{i===at?(k==='knight'?'♞':k==='rook'?'♜':'●'):wall?'▧':mark(i)||(selected(i)?'•':'')}
       </button>})}
     </div>
     <small>{t.wall} ▧ · {t.goal} ★ {k==='backward'?' · '+t.via+' ◆':''}</small>
     {p.highlight&&<small>{t.legal}</small>}
     {rows.map((r,j)=><div className="ac-route" key={j}>{k==='method'?(j?t.second:t.first)+' · ':''}{t.moves} {r.length} · {path(r)}</div>)}
     {k==='method'&&rows.length===1&&at===goal&&<button disabled={locked} onClick={()=>edit([current,[]])}>{t.second}<MoveRight size={16}/></button>}
     {k==='method'&&rows.length===2&&current[0]===rows[0][0]&&<p>{t.distinct}</p>}
     {p.minimum&&<small>{t.min} · {p.minimum}</small>}
    </>}
    {d.source&&<div className="ac-duo">{[false,true].map(target=><div key={String(target)}>
     <strong>{target?t.grid:t.original}</strong>
     <div className={'ac-grid '+(k==='mirror'?'axis':'')} style={{gridTemplateColumns:'repeat('+n+',1fr)'}}>
      {range(n*n).map(i=>target?<button key={i} className={lit(i)?'lit':''} disabled={locked} aria-label={coord(n,i)}
       aria-pressed={selected(i)} onClick={()=>pick(i,true)}/>:<span key={i} aria-label={coord(n,i)} className={d.source.includes(i)?'fill':''}/>)}
     </div></div>)}</div>}
    {k==='pattern'&&<>
      <div className="ac-numbers">{d.values.map(v=><b key={v}>{v}</b>)}<b>?</b></div>
      <input maxLength={6} value={num} disabled={locked} placeholder={t.answer} aria-label={t.answer} onChange={e=>{write(e.target.value);edit([[]])}}/>
    </>}
    {fig&&(k==='optimize'||p.highlight||done)&&<Figure state={{...fig,step:done?2:p.highlight?1:0}} lang={learn} path={[[0,0]]}/>}
    {k==='optimize'&&p.highlight&&<div className="ac-options">{[0,1,2].map(i=>{
      const w=d.values.length/3, legs=d.values.slice(i*w,(i+1)*w)
      return <strong key={i}>{'ABC'[i]} · {legs.join(' + ')} = ?</strong>
    })}</div>}
    {!board&&!d.source&&!d.numeric&&k!=='pattern'&&<div className="ac-options">
      {(k==='optimize'?[0,1,2]:d.options??range(d.pairs.length)).map(i=><button key={i} disabled={locked} aria-pressed={selected(i)}
       className={lit(i)?'lit':''} onClick={()=>pick(i,k==='cases')}>{d.choices?.[i]??(k==='optimize'?'ABC'[i]:k==='cases'?d.pairs[i].join(' + '):i)}</button>)}
    </div>}
   </div>
   <div className="ac-actions">
    {board&&<button disabled={locked||(!current.length&&rows.length===1)} onClick={()=>edit(current.length?[...rows.slice(0,-1),current.slice(0,-1)]:rows.slice(0,-1))}><Undo2 size={16}/>{t.undo}</button>}
    {!done&&<button disabled={busy} onClick={()=>{reset();edit([[]])}}><RefreshCw size={16}/>{t.reset}</button>}
    <button disabled={busy} onClick={()=>send('start')}>{t.fresh}</button>
    {done?<button className="button" onClick={()=>send('start',plan.skill,plan.levels[plan.skill])}>{t.next}<ArrowRight size={17}/></button>:
     <button className="button ac-check" disabled={!ready||busy} onClick={()=>send('check')}><Check size={18}/>{t.check}</button>}
   </div>
   <div role="status">
    {error&&<p>{t.error}</p>}
    {p.correct===false&&<p className="ac-note">{t.retry}</p>}
    {done&&<div className="ac-success"><strong>{p.independent?t.solo:t.guided}</strong>
      {board&&<p>{t.min} · {p.example![0].length}<br/>{t.example} · {path(p.example![0])}</p>}
      <p lang={learn}>{lines[5]}</p></div>}
   </div>
   {!done&&<div className="ac-coach">
    <strong><BrainCircuit size={18}/>{shell[ui].tutor}</strong>
    <div className="ac-actions">
     <button disabled={busy||p.hints>=2} onClick={()=>send('hint')}><Lightbulb size={17}/>{t.hint} {p.hints}/2</button>
     <button disabled={busy} onClick={()=>send('visual')}><ScanEye size={17}/>{t.visual}</button>
     <button disabled={busy} onClick={()=>send('alternative')}>{t.other}</button>
    </div>
    <form onSubmit={e=>{e.preventDefault();if(!busy&&query.trim())void send('coach')}}>
     <input aria-label={t.ask} placeholder={t.ask} maxLength={240} value={query} onChange={e=>ask(e.target.value)}/>
     <button disabled={!query.trim()||busy}>{teacher.send}</button>
    </form>
    {busy&&<button onClick={()=>{pending.current?.abort();work(false)}}>{teacher.thinking} · {teacher.cancel}</button>}
    {p.message&&<div className="ac-note" role="status">{p.mode&&<small>{p.mode==='local'?teacher.local:teacher.offline}</small>}<p lang={p.mode?explain:learn}>{p.message}</p></div>}
    {!sessionTutor.owned&&<Voice/>}
   </div>}
  </article>
 </section>
}
