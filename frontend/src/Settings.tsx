import {useEffect,useRef,useState} from 'react'
import {Settings2, X, ShieldCheck, ArrowRight} from 'lucide-react'
import {ParentDashboard} from './ParentDashboard'
import {languages,shell,usePrefs,type Lang,type Prefs} from './i18n/preferences'

export function Settings({update}:{update:(prefs:Prefs)=>void}){
  const p=usePrefs(),t=shell[p.ui]
  const ref=useRef<HTMLDialogElement>(null)
  const [family,show]=useState(false)
  const [build,setBuild]=useState<{version:string;build:string}>()
  useEffect(()=>{
    void fetch('/api/build',{cache:'no-store'}).then(response=>response.ok?response.json():null).then(setBuild).catch(()=>{})
  },[])
  return <>
    <button className="gear" title={t.settings} aria-label={t.settings} onClick={()=>{show(false);ref.current?.showModal()}}><Settings2 size={21}/></button>
    <dialog ref={ref} className={family?'parent-dialog':undefined} onClose={()=>show(false)} aria-labelledby="dialog-title">
      <div className="dialog-heading"><h2 id="dialog-title">{family?t.family:t.settings}</h2>
        <button aria-label={t.done} onClick={()=>ref.current?.close()}><X size={20}/></button></div>
      {family?<div className="parents"><ParentDashboard/><button onClick={()=>show(false)}>{t.settings}</button></div>:<>
        <fieldset><legend>{t.langs}</legend>
          {(['ui','learn','explain'] as const).map(k=><label key={k}>{t[k]}
            <select name={k} value={p[k]} onChange={e=>update({...p,[k]:e.target.value as Lang})}>
              {Object.entries(languages).map(([id,name])=><option key={id} lang={id} value={id}>{name}</option>)}
            </select>
          </label>)}
        </fieldset>
        <fieldset><legend>{t.appearance}</legend>
          {(['large','contrast','calm'] as const).map(k=><label key={k}>{t[k]}<input type="checkbox" checked={p[k]} onChange={e=>update({...p,[k]:e.target.checked})}/></label>)}
        </fieldset>
        <button className="family" onClick={()=>show(true)}><ShieldCheck size={19}/>{t.family}<ArrowRight size={18}/></button>
        <button className="button save" onClick={()=>ref.current?.close()}>{t.done}</button>
      </>}
      {build&&<small className="build-identity">{build.version} · {build.build}</small>}
    </dialog>
  </>
}

