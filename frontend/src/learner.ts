export let learnerId = 'default'
export let learnerName = ''
export let learnerNeedsOnboarding = false
export let parentLanguages: Partial<Record<'ui' | 'learn' | 'explain', 'ru' | 'en' | 'de'>> = {}
const flow='guided-onboarding-v3'
let channel:BroadcastChannel|undefined
type Destination={learner_id:string;destination:'diagnostics'|'home'}

export function markEnrolled(){learnerNeedsOnboarding=false}

function resetActivity(){
  for(const key of ['mt.related','mt.related.level','mt.new-assessment'])sessionStorage.removeItem(key)
}

export function followProfile(profile:Destination){
  resetActivity()
  sessionStorage.setItem('mt.expected-learner',profile.learner_id)
  history.replaceState(null,'',location.pathname+location.search+'#'+profile.destination)
  refreshLearner()
}

export async function connectLearner() {
  const request = window.fetch.bind(window)
  const response = await request('/api/learner', {cache:'no-store',headers:{'X-Owner-Flow':flow}})
  if (!response.ok) throw Error()
  const profile = await response.json()
  const expected=sessionStorage.getItem('mt.expected-learner')
  if(expected&&expected!==profile.id)throw Error('The active learner changed')
  sessionStorage.removeItem('mt.expected-learner')
  learnerId = profile.id
  learnerName = profile.name??''
  learnerNeedsOnboarding = Boolean(profile.needs_onboarding)
  parentLanguages = profile.languages
  channel = new BroadcastChannel('mt-learner')
  channel.onmessage = () => {
    resetActivity()
    history.replaceState(null,'',location.pathname+location.search+'#home')
    location.reload()
  }
  window.fetch = async (input, init) => {
    if (typeof input !== 'string' || !input.startsWith('/api/')) return request(input, init)
    const headers = new Headers(init?.headers)
    headers.set('X-Learner-Epoch', profile.epoch)
    headers.set('X-Owner-Flow',flow)
    const result = await request(input, {...init, headers})
    if (result.headers.get('X-Learner-Changed')){
      resetActivity()
      history.replaceState(null,'',location.pathname+location.search+'#home')
      location.reload()
    }
    return result
  }
}

export function refreshLearner(reloadLocal=true) {
  // Use the subscribed instance. A second channel in this tab would deliver
  // the notification back to us and replace the new learner's destination.
  channel?.postMessage('refresh')
  if(reloadLocal)location.reload()
}
