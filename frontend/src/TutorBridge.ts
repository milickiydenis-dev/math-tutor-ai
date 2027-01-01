import {createContext,useContext,useEffect,useRef} from 'react'
import type {Lang} from './i18n/preferences'

export type Workspace='home'|'diagnostics'|'learning'|'practice'|'academy'|'lab'|'homework'|'progress'
export type Activity={lesson?:number;revision?:number;training?:string;skill?:string;
  seed?:number;level?:1|2|3;model?:string;assignment?:string;task_number?:number;review?:number}
export type WorkspaceActivity={ref:Activity;key:string;next?:()=>void}
export type Registration={nickname:string;age?:number|null;school_year?:number|null;
  ui:Lang;learn:Lang;explain:Lang;minutes?:number;assessment_minutes:number;interests?:string[]}
type Bridge={active:boolean;owned:boolean;ready:boolean;assessmentReady:boolean;silent:boolean;
  startGuided:()=>void;startSilent:()=>void;enroll:(registration:Registration)=>Promise<boolean>;
  register:(page:Workspace,activity:WorkspaceActivity|null)=>void}
export const TutorBridge=createContext<Bridge>({active:false,owned:false,ready:false,assessmentReady:false,silent:false,
  startGuided:()=>{},startSilent:()=>{},enroll:async()=>false,register:()=>{}})
export function useTutorActivity(page:Workspace,key:string,ref:Activity,next?:()=>void){
  const tutor=useContext(TutorBridge)
  const callback=useRef(next)
  callback.current=next
  const serial=JSON.stringify(ref)
  useEffect(()=>{
    if(!tutor.active||!key)return
    tutor.register(page,{key,ref:JSON.parse(serial),next:()=>callback.current?.()})
    return ()=>tutor.register(page,null)
  },[page,key,serial,tutor.active,tutor.register])
  return tutor
}
