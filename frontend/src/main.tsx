import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Orbit, House, ScanSearch, BookOpen, Dumbbell, ChartNoAxesColumn, CalendarDays, Globe2, ChevronDown } from 'lucide-react'
import '@fontsource-variable/manrope'
import './style.css'
import { KnowledgeMap } from './KnowledgeMap'
import { Diagnostic } from './Diagnostic'
import { Training } from './Training'
import { Learning } from './Learning'
import { Shapes,BrainCircuit,ClipboardList } from 'lucide-react'
import {Homework} from './Homework'
import {homeworkText} from './i18n/homework'
import {Academy} from './Academy'
import {academyText} from './i18n/academy'
import { Laboratory } from './visual/Visual'
import {Preferences,initial,languages,dictionaries,shell,type Lang,type Prefs} from './i18n/preferences'
import {Dashboard} from './Dashboard'
import {Settings} from './Settings'
import './design.css'
import {connectLearner,learnerId,parentLanguages} from './learner'
import {TutorShell} from './TutorShell'

const icons={home:House,diagnostics:ScanSearch,learning:BookOpen,practice:Dumbbell,academy:BrainCircuit,homework:ClipboardList,lab:Shapes,progress:ChartNoAxesColumn}
const pages=Object.keys(icons) as (keyof typeof icons)[]
const current=()=>pages.find(page=>location.hash==='#'+page)??'home'

function Status({t}:{t:typeof dictionaries.ru}) {
  const [status, set] = useState(0)
  useEffect(() => {
    const check = () => fetch('/api/health', {signal: AbortSignal.timeout(4000)})
      .then(r => r.json()).then(data => set(data.status === 'ok' ? 1 : 2)).catch(() => set(2))
    check()
    const timer = setInterval(check, 30000)
    return () => clearInterval(timer)
  }, [])
  return <div role="status" className={'status s'+status}>{t.status[status]}</div>
}


function App(){
  const [prefs,setPrefs]=useState<Prefs>(()=>({...initial(learnerId),...parentLanguages}))
  const {ui}=prefs,t=dictionaries[ui],copy=shell[ui]
  const [page,setPage]=useState(current)
  useEffect(()=>{
    const change=()=>{setPage(current());window.scrollTo(0,0)}
    const onboarding=(event:Event)=>setPrefs(saved=>({...saved,...(event as CustomEvent<Partial<Prefs>>).detail}))
    window.addEventListener('hashchange',change)
    window.addEventListener('mt-onboarded',onboarding)
    return ()=>{window.removeEventListener('hashchange',change);window.removeEventListener('mt-onboarded',onboarding)}
  },[])
  useEffect(()=>{
    document.documentElement.lang=ui
    document.documentElement.className=['large','contrast','calm'].filter(k=>prefs[k as keyof Prefs]).join(' ')
    try{localStorage.setItem(learnerId==='default'?'mt.preferences.v1':'mt.preferences.'+learnerId,JSON.stringify(prefs))}catch{ /* Session only */ }
  },[prefs])
  const label=(id:keyof typeof icons)=>id==='home'?t.home:id==='academy'?academyText[ui].short:id==='homework'?homeworkText[ui].title:t.sections[id][0]
  return <Preferences.Provider value={prefs}>
    <aside><a className="brand" href="#home"><span><Orbit size={26}/></span>Math Tutor <b>AI</b></a>
      <nav aria-label={t.navigation}>{pages.map(id=>{
        const Icon=icons[id]
        return <a key={id} href={'#'+id} aria-current={page===id?'page':undefined}><Icon size={21}/>{label(id)}</a>
      })}</nav>
      <Status t={t}/>
    </aside>
    <main data-page={page} data-learner={learnerId}>
      <header><h1>{page==='academy'?academyText[ui].title:label(page)}</h1>
        <time><CalendarDays size={17}/>{new Intl.DateTimeFormat(t.locale,{weekday:'short',day:'numeric',month:'long'}).format(new Date())}</time>
        <label className="locale" title={copy.langs+' · '+copy.all}><Globe2 size={18}/>{ui.toUpperCase()}<ChevronDown size={15}/>
          <select aria-label={copy.langs+' · '+copy.all} value={ui} onChange={e=>{
            const lang=e.target.value as Lang
            setPrefs({...prefs,ui:lang,learn:lang,explain:lang})
          }}>{Object.entries(languages).map(([id,name])=><option key={id} value={id}>{name}</option>)}</select>
        </label>
        <Settings update={setPrefs}/>
      </header>
      <TutorShell page={page}>{page==='home'?<Dashboard/>:page==='learning'?<Learning/>:page==='diagnostics'?<Diagnostic/>:
       page==='practice'?<Training/>:page==='academy'?<Academy/>:page==='homework'?<Homework/>:page==='lab'?<Laboratory/>:<KnowledgeMap/>}
      </TutorShell>
    </main>
  </Preferences.Provider>
}
const root=createRoot(document.getElementById('root')!)
void connectLearner().then(()=>root.render(<App/>)).catch(()=>root.render(
  <p role="alert">{shell[initial().ui].offline}</p>
))


