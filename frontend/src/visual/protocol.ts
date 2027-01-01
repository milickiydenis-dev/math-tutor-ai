export const bounds = {
  number_line:[[-10000,10000],[-10000,10000]],
  fraction:[[0,35],[1,35],[0,35],[1,35]],
  array:[[1,10000],[1,100]], place:[[0,9999],[0,9999]],
  balance:[[1,30],[-30,30],[-1000,1000]], geometry:[[1,30],[1,30],[0,1]],
  coordinate:[[-5,5],[-10,10],[-8,8]],pattern:[[-50,50],[-30,30]],
  rotation:[[-30,30],[-30,30],[-1,1]],paths:[[1,8],[1,6]]
}
export type Kind=keyof typeof bounds
const objectives:Record<Kind,string[]>={
  number_line:['signedsum','add','subtract','left'],fraction:['fracsum','equiv','common'],array:['multiply','divide','cases'],
  place:['decsum'],balance:['linear','equation'],geometry:['area','perimeter'],coordinate:['variable'],
  pattern:['pattern'],rotation:['turn'],paths:['optimize']
}
export type Spec={version:2;kind:Kind;objective:string;values:number[];interaction:'explore'|'step'|'inspect'}
export type Op='show'|'change'|'highlight'|'next'|'manipulate'|'predict'|'reset'|'switch'
export type Action={version:2;skill:string;action:Op;visual:Spec;index?:number;value?:number}
export type State={spec:Spec;original:Spec;step:number;focus:number;prompt:string;alternate:boolean}
const exact=(obj:object,keys:string[])=>Object.keys(obj).every(k=>keys.includes(k))
export function valid(s:Spec):boolean{
  if(!s||s.version!==2||typeof s.kind!=='string'||!Object.hasOwn(bounds,s.kind)
    ||!exact(s,['version','kind','objective','interaction','values'])
    ||!objectives[s.kind].includes(s.objective)||!['step','inspect','explore'].includes(s.interaction)
    ||!Array.isArray(s.values))return false
  const v=s.values
  const limits=s.kind==='paths'&&[4,6,9,12].includes(v.length)?v.map(()=>[1,160]):bounds[s.kind]
  return limits.length===v.length&&v.every((n,i)=>Number.isSafeInteger(n)&&n>=limits[i][0]&&n<=limits[i][1])
    &&(s.kind!=='fraction'||(v[0]<=v[1]&&v[2]<=v[3]))&&(s.kind!=='rotation'||v[2]!==0)
    &&(s.objective!=='divide'||v[0]%v[1]===0)
}
export function control(state:State|null,cmd:Action):State|null{
  if(!cmd||cmd.version!==2||!valid(cmd.visual)||cmd.skill!==cmd.visual.objective||
    !exact(cmd,['version','skill','action','visual','index','value']))return state
  const {action,visual,index,value}=cmd
  if((['change','highlight'].includes(action))!==(index!==undefined)||
     (action==='change')!==(value!==undefined))return state
  if(index!==undefined&&(!Number.isInteger(index)||index<0||index>=visual.values.length))return state
  const initial=(spec:Spec)=>({spec,original:spec,step:0,focus:-1,prompt:'',alternate:false})
  if(action==='show')return initial(visual)
  if(!state||visual.kind!==state.spec.kind||visual.objective!==state.spec.objective||
     visual.interaction!==state.spec.interaction||visual.values.some((n,i)=>n!==state.spec.values[i]))return state
  switch(action){
    case 'reset':return initial(state.original)
    case 'highlight':return {...state,focus:index!}
    case 'next':return {...state,step:Math.min(2,state.step+1),prompt:''}
    case 'predict':case 'manipulate':return {...state,prompt:action}
    case 'switch':return {...state,alternate:!state.alternate}
    case 'change':{
      if(visual.interaction!=='explore')return state
      const values=[...visual.values]
      values[index!]=value!
      const spec={...visual,values}
      return valid(spec)?{...state,spec,focus:index!,prompt:'',step:0}:state
    }
    default:return state
  }
}
export function gcd(a:number,b:number):number{return b?gcd(b,a%b):Math.abs(a)}
export function rational(n:number,d:number){
  const k=gcd(n,d)
  return d===k?String(n/k):n/k+'/'+d/k
}
export function rotate(x:number,y:number,d:number){return [d*y,-d*x]}
export function best(v:number[]){
  const width=v.length===4?2:v.length/3
  const totals=Array.from({length:v.length/width},(_,i)=>v.slice(i*width,(i+1)*width).reduce((a,b)=>a+b,0))
  return {width,totals,min:Math.min(...totals)}
}

