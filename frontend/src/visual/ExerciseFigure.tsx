import type {Lang} from '../i18n/preferences'

export type ExerciseSpec =
  | {type:'fraction'|'segment';divisions:number;marked:number}
  | {type:'signed';points:[number,number]}
  | {type:'angle';degrees:number}
  | {type:'board';size:number;marks:number[]}
  | {type:'net';labels:string[];rotation:number}

const labels={
  en:{fraction:'Equal parts',segment:'Marked point between zero and one',signed:'Number line',angle:'Protractor with five-degree graduations',net:'Cube net',board:'Marked chessboard'},
  ru:{fraction:'Равные доли',segment:'Отмеченная точка между нулём и единицей',signed:'Числовая прямая',angle:'Транспортир с делениями через пять градусов',net:'Развёртка куба',board:'Отмеченные клетки на доске'},
  de:{fraction:'Gleich große Teile',segment:'Markierter Punkt zwischen null und eins',signed:'Zahlenstrahl',angle:'Winkelmesser mit Teilstrichen alle fünf Grad',net:'Würfelnetz',board:'Markierte Felder auf dem Schachbrett'}
}
const ink='#27345e', violet='#5746cf', mint='#cdf0e6', pale='#e6e9f4'
const range=(n:number)=>Array.from({length:n},(_,i)=>i)
export function ExerciseFigure({spec,lang}:{spec?:ExerciseSpec;lang:Lang}){
  if(!spec)return null
  let drawing
  let box='0 0 480 155'
  if(spec.type==='fraction'||spec.type==='segment'){
    const {divisions:n,marked}=spec
    if(!Number.isInteger(n)||n<2||n>10||!Number.isInteger(marked)||marked<1||marked>=n)return null
    const x=(i:number)=>30+420*i/n
    drawing=spec.type==='fraction'?range(n).map(i=><rect key={i} x={x(i)} y={46} width={420/n-3} height={57} rx={5}
      fill={i<marked?violet:pale} stroke={ink}/>):<>
      <line x1="30" x2="450" y1="75" y2="75" stroke={ink} strokeWidth="3"/>
      {range(n+1).map(i=><line key={i} x1={x(i)} x2={x(i)} y1="66" y2="84" stroke={ink} strokeWidth="2"/>)}
      <circle cx={x(marked)} cy="75" r="9" fill={violet}/>
      <text x="30" y="115" textAnchor="middle">0</text><text x="450" y="115" textAnchor="middle">1</text>
    </>
  }else if(spec.type==='signed'){
    if(spec.points.length!==2||spec.points.some(p=>!Number.isInteger(p)||Math.abs(p)>60))return null
    const low=Math.min(0,...spec.points)-2, high=Math.max(0,...spec.points)+2
    const x=(v:number)=>30+420*(v-low)/(high-low)
    const ticks=[...new Set([low,0,...spec.points,high])].sort((a,b)=>a-b)
    drawing=<>
      <line x1="26" x2="454" y1="75" y2="75" stroke={ink} strokeWidth="3"/>
      {ticks.map((v,i)=><g key={v}><line x1={x(v)} x2={x(v)} y1="68" y2="83" stroke={ink}/>
        <text x={x(v)} y={i%2?54:108} textAnchor="middle">{v}</text></g>)}
      {spec.points.map((v,i)=><circle key={i} cx={x(v)} cy="75" r="7" fill={violet}/>)}
    </>
  }else if(spec.type==='angle'){
    if(!Number.isInteger(spec.degrees)||spec.degrees<5||spec.degrees>175||spec.degrees%5)return null
    box='0 0 480 250'
    const point=(degree:number,r:number)=>[240+r*Math.cos(degree*Math.PI/180),218-r*Math.sin(degree*Math.PI/180)]
    const [ex,ey]=point(spec.degrees,164)
    drawing=<>
      <path d="M75 218 A165 165 0 0 1 405 218" fill="none" stroke={ink} strokeWidth="2"/>
      {range(37).map(i=>{
        const degree=i*5, major=i%3===0
        const [x,y]=point(degree,164),[u,v]=point(degree,major?148:156),[tx,ty]=point(degree,184)
        return <g key={i}><line x1={x} y1={y} x2={u} y2={v} stroke={ink}/>
          {major&&<text x={tx} y={ty+5} textAnchor="middle" fontSize="13">{degree}°</text>}</g>
      })}
      <path d={`M404 218 H240 L${ex} ${ey}`} fill="none" stroke={violet} strokeWidth="4"/>
    </>
  }else if(spec.type==='board'){
    const {size:n,marks}=spec
    if(!Number.isInteger(n)||n<4||n>6||marks.some(i=>!Number.isInteger(i)||i<0||i>=n*n))return null
    box='0 0 480 290'
    const width=220/n
    drawing=range(n*n).map(i=>{
      const r=Math.floor(i/n),c=i%n,x=130+c*width,y=30+r*width, marked=marks.includes(i)
      return <g key={i}><rect x={x} y={y} width={width} height={width}
        fill={marked?mint:(r+c)%2?pale:'#fff'} stroke={ink} strokeWidth=".5"/>
        <text x={x+width/2} y={y+width/2+5} textAnchor="middle" fontWeight={marked?800:400} fontSize={marked?16:10}>
          {String.fromCharCode(65+c)}{r+1}{marked?' •':''}</text></g>
    })
  }else if(spec.type==='net'){
    if(spec.labels.length!==6||new Set(spec.labels).size!==6||spec.labels.some(s=>!/^([A-F])$/.test(s)))return null
    box='0 0 480 300'
    const coords=[[-1,0],[0,0],[1,0],[2,0],[0,-1],[0,1]]
    drawing=coords.map(([c,r],i)=>{
      for(let j=0;j<Math.min(3,spec.rotation);j++)[c,r]=[-r,c]
      const x=215+c*48,y=125+r*48
      return <g key={i}><rect x={x} y={y} width="48" height="48" fill={i>3?mint:pale} stroke={ink}/>
        <text x={x+24} y={y+30} textAnchor="middle" fontSize="19">{spec.labels[i]}</text></g>
    })
  }
  return <svg viewBox={box} className="diagram" role="img" aria-label={labels[lang][spec.type]}>{drawing}</svg>
}
