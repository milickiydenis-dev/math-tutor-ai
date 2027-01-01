import type {Lang} from './i18n/preferences'

export type TeacherSettings={voice:string;rate:number;device:'cuda'|'cpu';language:Lang}
export type TeacherRuntime={device:string;phase:'idle'|'loading'|'ready'|'speaking'|'busy'|'error';voice:string}
