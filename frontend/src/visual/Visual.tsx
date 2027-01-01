import {usePrefs,shell} from '../i18n/preferences'
import {useEffect,useState} from 'react'
import {ArrowRight, RotateCcw, Lightbulb, LayoutGrid} from 'lucide-react'
import {visualText} from '../i18n/visual'
import {bounds,control,valid,type Action,type Op,type State} from './protocol'
import {registry,type Language} from './Models'
import './visual.css'
import {voiceStep,stopVoice} from '../Voice'
import {useTutorActivity} from '../TutorBridge'

export function Figure({state,lang,path}:{state:State; lang:Language; path:number[][]}){
  const k=state.spec.kind,t=visualText[lang][k]
  const Model=registry[k]
  return <svg viewBox="0 0 560 262" className={'diagram '+(state.alternate?'alternate':'')}
    data-model={k} role="group" aria-live="polite" aria-label={t[0]+' · '+state.spec.values.join(', ')}>
    <title>{t[0]}</title><Model s={state} lang={lang} path={path}/>
  </svg>
}

export function Visual({command,lang='ru'}:{command:Action; lang?:Language}){
  const [state,set]=useState(()=>control(null,command))
  const [path,route]=useState([[0,0]])
  useEffect(()=>{
    set(previous=>control(previous,command))
  },[command])
  if(!state)return null
  const {spec,step,focus,prompt}=state
  const k=spec.kind,t=visualText[lang],strings=t[k],labels=strings[1].split('|')
  const explore=spec.interaction==='explore'
  function send(action:Op,index?:number,value?:number){
    if(action==='change'||action==='reset')route([[0,0]])
    const cmd:Action={action,version:2,visual:spec,skill:spec.objective}
    if(index!==undefined)cmd.index=index
    if(value!==undefined)cmd.value=value
    const updated=control(state,cmd)
    set(updated)
    if(updated&&!explore&&action!=='highlight'){
      const cue=updated.prompt==='predict'?'predict':updated.alternate?'alternate':['start','next','check'][updated.step]
      void voiceStep(k,lang,cue)
    }
  }
  const [x,y]=path[path.length-1]
  const grid=k==='paths'&&spec.values.length===2
  return <section className="visual" lang={lang} aria-label={strings[0]}>
    <div className="viz-title"><strong>{strings[0]}</strong>
      <button onClick={()=>send('reset')}><RotateCcw size={16}/>{t.reset}</button></div>
    <Figure state={state} lang={lang} path={path}/>
    {!explore&&<div className="visual-values">{spec.values.map((n,i)=>
      <button key={i} aria-pressed={i===focus} onClick={()=>send('highlight',i)}>{n}</button>)}</div>}
    {grid&&<div className="route-controls">
      {([[0,-1,'↑'],[-1,0,'←'],[1,0,'→'],[0,1,'↓']] as const).map(([dx,dy,icon])=>
        <button key={icon} disabled={x+dx<0||y+dy<0||x+dx>spec.values[0]||y+dy>spec.values[1]||path.length>100}
          onClick={()=>route([...path,[x+dx,y+dy]])}>{icon}</button>)}
      <button disabled={path.length<2} onClick={()=>route(path.slice(0,-1))}>{t.undo}</button>
    </div>}
    {explore&&<div className="parameters">
      {spec.values.map((n,i)=>{
        const boolean=(k==='geometry'||k==='rotation')&&i===2
        let [min,max]=bounds[k][i]
        if(k==='fraction') {if(i%2)min=Math.max(1,spec.values[i-1]);else max=spec.values[i+1]}
        if(k==='number_line'){min=-50;max=50}
        if(k==='array')max=20
        return <label key={i} className={focus===i?'focus':''}>
          <span>{labels[i]} <b>{boolean?'':n}</b></span>
          {boolean?<input type="checkbox" checked={n===1} onChange={e=>send('change',i,e.target.checked?1:k==='rotation'?-1:0)}/>:
            <input type="range" min={min} max={max} value={n} onFocus={()=>send('highlight',i)}
              onChange={e=>send('change',i,+e.target.value)}/>}
        </label>
      })}
    </div>}
    <div className="viz-note" aria-live="polite">
      <b>{step+1}/3</b>
      {prompt==='predict'?t.predict:prompt==='manipulate'?t.manipulate:state.alternate?t.alternate[k]:step===2?t.result+' · '+strings[3]:strings[step+2]}
    </div>
    <div className="viz-actions">
      <button onClick={()=>send('predict')}><Lightbulb size={16}/>{t.ask}</button>
      {explore&&<button onClick={()=>send('manipulate')}>{t.try}</button>}
      <button aria-pressed={state.alternate} onClick={()=>send('switch')}>{t.switch}</button>
      <button className="advance-viz" onClick={()=>send(step===2?'reset':'next')}>{step===2?t.reset:t.next}<ArrowRight size={16}/></button>
    </div>
  </section>
}

export function ModelHelp({command,lang='ru'}:{command?:Action;lang?:Language}){
  if(!command||!valid(command.visual))return null
  return <details className="model-help" onToggle={e=>{
    if(e.currentTarget.open)void voiceStep(command.visual!.kind,lang,'start')
    else stopVoice()
  }}><summary>{visualText[lang].open}</summary>
    <Visual command={command} lang={lang}/></details>
}

export function Laboratory(){
  const [models,set]=useState<Action[]>([])
  const [index,select]=useState(0)
  const {ui:lang}=usePrefs()
  const [failed,fail]=useState(false)
  const [gallery,toggle]=useState(false)
  const t=visualText[lang]
  useTutorActivity('lab',models[index]?.skill??'',{model:models[index]?.skill})
  useEffect(()=>{fetch('/api/visuals').then(r=>r.json()).then((items:Action[])=>set(items.filter(a=>control(null,a)!==null))).catch(()=>fail(true))},[])
  return <section className="lab" lang={lang}>
    <div className="viz-title"><strong>{t.title}</strong>
      <button className="gallery-toggle" onClick={()=>toggle(!gallery)}><LayoutGrid size={18}/>{gallery?t.back:t.all}</button>
      {failed&&<p role="alert">{shell[lang].offline}</p>}
    </div>
    {gallery?<div className="gallery">{models.map((m,i)=><button key={m.skill} onClick={()=>{select(i);toggle(false)}}>
      <strong>{t[m.visual.kind][0]}</strong>
      <Figure state={control(null,m)!} path={[[0,0]]} lang={lang}/>
    </button>)}</div>:<>
      <div className="model-picker">{models.map((m,i)=><button key={m.skill} aria-pressed={index===i}
        onClick={()=>select(i)}>{t[m.visual.kind][0]}</button>)}</div>
      {models[index]&&<Visual command={models[index]} lang={lang} key={index}/>}
    </>}
  </section>
}

