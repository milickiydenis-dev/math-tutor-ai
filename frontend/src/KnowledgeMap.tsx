import { useEffect, useState } from 'react'
import { flushSync } from 'react-dom'
import {dictionaries,usePrefs,localDate,type Lang} from './i18n/preferences'
import { ChevronDown, Network } from 'lucide-react'
import { ru } from './i18n/ru'
import { exerciseText } from './i18n/exercises'
import './map.css'

type Topic = { id: string; labels: Record<Lang,string> }
type Skill = Topic & {
  domain: string
  objective: Topic['labels']
  strategies: string[]
  prerequisites: string[]
}
export type View = {
  progression:Partial<Record<string,{state:keyof typeof ru.map.states;due:string;count:number}>>
  generated:string[]
  practice:Partial<Record<string,{total:number;independent:number;assisted:number}>>
  curriculum: { tracks: Topic[]; strategies: Topic[]; domains: (Topic & { track: string })[]; competencies: Skill[] }
  school?: { grades: Record<string, [number, number]> } | null
  coverage: string[]
  profile: Partial<Record<string, {
    state: keyof typeof ru.map.states
    estimate: 'strength' | 'possible_gap' | 'insufficient'
    evidence_count: number
    uncertainty: 'high' | 'moderate'
    observations: {correct: boolean; independent: boolean; hints_used: number}[]
  }>>
}

export function KnowledgeMap() {
  const {ui:language,learn}=usePrefs()
  const [track, setTrack] = useState('')
  const [grades, showGrades] = useState(false)
  const t = dictionaries[language].map
  const ex = exerciseText[language]
  const [view, setView] = useState<View>()
  const [error, setError] = useState(false)
  const [attempt, retry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setError(false)
    fetch('/api/knowledge', { signal: controller.signal })
      .then(response => {
        if (!response.ok) throw Error()
        return response.json()
      })
      .then(setView)
      .catch(() => { if (!controller.signal.aborted) setError(true) })
    return () => controller.abort()
  }, [attempt])

  if (error) return <section role="alert">{t.error} <button onClick={() => retry(attempt + 1)}>{t.retry}</button></section>
  if (!view) return <p role="status">{t.loading}</p>
  const { domains, competencies, tracks, strategies } = view.curriculum
  const names = new Map(competencies.map(c => [c.id, c.labels[language]]))
  const ways = new Map(strategies.map(s => [s.id, s.labels[language]]))
  const visible = domains.filter(d => !track || d.track === track)
  const count = competencies.filter(c => visible.some(d => d.id === c.domain)).length

  function reveal(id: string) {
    const domain = competencies.find(c => c.id === id)?.domain
    if (!visible.some(d => d.id === domain)) {
      flushSync(() => setTrack(domains.find(d => d.id === domain)?.track ?? ''))
    }
    const target = document.getElementById('skill-' + id)
    const group = target?.closest('details')
    if (target && group) {
      group.open = true
      target.focus({preventScroll:true})
      target.scrollIntoView({block:'center'})
    }
  }

  return <section className="knowledge" lang={language}>
    <div className="map-title">
      <h2><Network/>{t.title}</h2>
      <span>{t.areas} · {visible.length}</span>
      <span>{t.skills} · {count}</span>

      <p>{t.intro}</p>
    </div>
    <section className="profile">
      <h3>{t.profile}</h3>
      <small>{t.preliminary} · {t.covered} {view.coverage.length} / {competencies.length}</small>
      {(['strength','possible_gap','insufficient'] as const).map(group => {
        const skills = competencies.filter(c => view.profile[c.id]?.estimate === group)
        return <div key={group} className={group}>{t[group]} · {skills.length}
          {skills.map(c => <button key={c.id} onClick={() => reveal(c.id)}>
            {names.get(c.id)} · {view.profile[c.id]?.evidence_count}
          </button>)}
        </div>
      })}
      <div>{t.unseen} · {competencies.length - Object.keys(view.profile).length}
        <small>{t.outside} · {competencies.length - view.coverage.length}</small>
      </div>
    </section>
    <div className="tracks" role="group" aria-label={t.all}>
      <button aria-pressed={!track} onClick={() => setTrack('')}>{t.all}</button>
      {tracks.map(item => <button key={item.id} data-track={item.id} aria-pressed={track === item.id}
        onClick={() => setTrack(item.id)}>{item.labels[language]}</button>)}
    </div>
    {view.school && <label className="school-option">
      <input type="checkbox" checked={grades} onChange={e => showGrades(e.target.checked)}/>{t.grades}
    </label>}
    {visible.map((domain, i) => {
      const skills = competencies.filter(c => c.domain === domain.id)
      return <details key={track + ':' + domain.id} open={i === 0}>
        <summary><span>{String(i + 1).padStart(2, '0')}</span>{domain.labels[language]}
          <small>{skills.length}</small><ChevronDown size={20}/>
        </summary>
        {skills.map(c => {
          const record = view.profile[c.id]
          const training = view.practice[c.id]
          const progress = view.progression[c.id]
          const state = progress?.state ?? record?.state ?? 'unknown'
          const range = view.school?.grades[c.id]
          return <article id={'skill-' + c.id} tabIndex={-1} key={c.id}>
            <div className="skill-name">
              <h3>{c.labels[language]}</h3>
              {grades && range && <small>{t.grade} {Array.from(new Set(range)).join('–')}</small>}
              <span className={'mastery ' + state}>{t.states[state]}</span>
            </div>
            <p>{c.objective[learn]}</p>
            {progress && <p className="strategies">{t.allEvidence} · {progress.count} · {t.reviewDate} · {localDate(progress.due,language)}</p>}
            <p className="strategies">{view.generated.includes(c.id) ? ex.generated : ex.unsupported}</p>
            {training && <p className="practice-count">{ex.progress} · {training.total} · {ex.total} · {training.independent} · {ex.helped} · {training.assisted}</p>}
            {record ? <p className="evidence">
              <b>{t[record.estimate]}</b> · {t[record.uncertainty]}<br/>
              {t.evidence} · {record.evidence_count} · {t.independent} · {record.observations.filter(o => o.correct && o.independent).length}
              {' · '}{t.hints} · {record.observations.filter(o => o.hints_used > 0).length}
            </p> : <small>{view.coverage.includes(c.id) ? t.unseen : t.outside}</small>}
            <p className="strategies">{t.ways} · {c.strategies.map(id => ways.get(id)).join(' · ')}</p>
            <div className="needs">
              {c.prerequisites.length ? <>{t.needs}
                {c.prerequisites.map(id => <button key={id} onClick={() => reveal(id)}>{names.get(id)}</button>)}
              </> : t.none}
            </div>
          </article>
        })}
      </details>
    })}
  </section>
}

