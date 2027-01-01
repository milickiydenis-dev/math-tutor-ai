import {useEffect,useState} from 'react'
import {ArrowRight,ArrowUpRight,Clock3,Layers3,BookOpen,Shapes,Dumbbell,Compass,Brain,Crown,Box,GraduationCap,Sigma,ClipboardList} from 'lucide-react'
import type {View} from './KnowledgeMap'
import type {Lesson} from './Learning'
import {usePrefs,dictionaries,shell} from './i18n/preferences'
import {lessons} from './i18n/lesson'
import {Onboarding,type Lifecycle} from './Onboarding'
import {onboardingText} from './i18n/onboarding'
import {LearnerProfiles} from './LearnerProfiles'

const icons=[Sigma,Brain,Crown,Box,GraduationCap]
export function Dashboard(){
  const {ui,learn}=usePrefs()
  const t=shell[ui],l=lessons[ui],copy=dictionaries[ui]
  const lifecycle=onboardingText[ui]
  const [data,set]=useState<[View,Lesson,{status:string},Lifecycle]>()
  const [failed,fail]=useState(false)
  useEffect(()=>{
    const read=async (name:string)=>{const r=await fetch('/api/'+name);if(!r.ok)throw Error();return r.json()}
    Promise.all([read('knowledge'),read('lesson'),read('diagnostic'),read('onboarding')]).then(set).catch(()=>fail(true))
  },[])
  if(!data)return <><LearnerProfiles/><p role="status">{failed?t.offline:l.loading}</p></>
  const [view,lesson,diagnostic,journal]=data
  if(journal.new)return <><LearnerProfiles/><Onboarding tracks={view.curriculum.tracks}/></>
  const active=['paused','active'].includes(lesson.status)
  const assessment=!active&&['paused','active'].includes(diagnostic.status)
  const plan=active?lesson.plan:lesson.recommendation
  const current=active?lesson.index:1
  const skill=lesson.skills[plan[current].skill]
  const {tracks,domains,competencies}=view.curriculum
  const firstPlan=!active&&!assessment&&lesson.status==='idle'&&journal.provisional
  return <div className="dashboard">
    <LearnerProfiles/>
    <section className="spotlight">
      <img alt="" src="/explore.svg"/>
      <div>
        <span className="eyebrow"><Compass size={17}/>{journal.nickname|| (active||assessment?t.continue:t.next)}</span>
        <h2>{assessment?lifecycle.checkin:firstPlan?lifecycle.plan:skill.labels[learn]}</h2>
        <p>{assessment?copy.diagnostic.saved:firstPlan?lifecycle.provisional:skill.goals[learn]}</p>
        <a className="button" href={assessment||firstPlan?'#diagnostics':'#learning'}>{assessment?lifecycle.resumeCheck:active?lifecycle.resumeLesson:firstPlan?copy.diagnostic.results:t.open}<ArrowRight size={19}/></a>
      </div>
    </section>
    <div className="board">
      <section className="panel agenda">
        <h2><BookOpen/>{t.today}<small><Clock3 size={15}/>{lesson.minutes} {l.minutes}</small></h2>
        {plan.map((s,i)=><a href="#learning" key={i} className={active&&i===current?'now':''}>
          <span>{String(i+1).padStart(2,'0')}</span><div><b>{l.phase[s.phase]}</b><p>{lesson.skills[s.skill].labels[learn]}</p></div><ArrowUpRight size={16}/></a>)}
      </section>
      <section className="panel overview">
        <h2><Layers3/>{t.progress}</h2>
        <p>{Object.keys(view.progression).length?t.known:t.empty}</p>
        {tracks.map((track,i)=>{
          const list=competencies.filter(c=>domains.find(d=>d.id===c.domain)?.track===track.id)
          const count=list.filter(c=>view.progression[c.id]?.count).length
          const Icon=icons[i]
          return <div data-track={track.id} className="meter" key={track.id}>
            <span><Icon size={20}/></span><div><b>{track.labels[ui]}</b><small>{count} / {list.length}</small>
            <progress value={count} max={list.length} aria-label={track.labels[ui]}/></div>
          </div>
        })}
        <a href="#progress">{copy.sections.progress[0]} <ArrowRight size={16}/></a>
      </section>
    </div>
    <section className="quick" aria-label={t.quick}>
      {(['practice','lab'] as const).map((id,i)=><a className="panel" key={id} href={'#'+id}>
        <span>{i?<Shapes/>:<Dumbbell/>}</span><div><b>{copy.sections[id][0]}</b><p>{copy.sections[id][1]}</p></div><ArrowUpRight size={18}/></a>)}
    </section>
    <section className="quick lifecycle-tiles" aria-label={t.quick}>
      <a className="panel" href="#academy"><span><Brain/></span><div><b>{lifecycle.academy}</b></div><ArrowUpRight size={18}/></a>
      <a className="panel" href="#homework"><span><ClipboardList/></span><div><b>{lifecycle.homework}</b>
        {journal.pending_homework>0&&<p>{lifecycle.pending} · {journal.pending_homework}</p>}</div><ArrowUpRight size={18}/></a>
    </section>
  </div>
}

