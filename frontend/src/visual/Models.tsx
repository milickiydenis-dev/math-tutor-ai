import type {ReactNode} from 'react'
import {best,gcd,rational,rotate,type State,type Kind} from './protocol'
import {visualText} from '../i18n/visual'

export type Language='ru'|'de'|'en'
type Props={s:State; lang:Language; path:number[][]}
const violet='#6849df',green='#108676',amber='#be640e',faint='#d9def1',ink='#292958'
const seq=(n:number)=>Array.from({length:n},(_,i)=>i)
function label(x:number,y:number,text:string|number,color=ink,size=19){
  return <text x={x} y={y} textAnchor="middle" fill={color} fontSize={size} fontWeight="700">{text}</text>
}
function line(x:number,y:number,u:number,v:number,color=faint,width=2){
  return <line x1={x} y1={y} x2={u} y2={v} stroke={color} strokeWidth={width} strokeLinecap="round"/>
}

const sign=(n:number)=>n<0?'− '+Math.abs(n):'+ '+n
function NumberLine({s}:Props){
  const [a,b]=s.spec.values,end=a+b
  const min=Math.min(a,end),max=Math.max(a,end)
  const span=Math.max(2,max-min),gap=Math.max(1,Math.ceil(span/6))
  const low=Math.floor(min/gap)*gap-gap,high=Math.ceil(max/gap)*gap+gap
  const x=(n:number)=>56+(n-low)*448/(high-low)
  const color=s.focus===1?amber:green
  return <>
    {label(280,36,a+' '+sign(b)+' = '+(s.step===2?end:'?'))}
    {line(32,162,528,162,ink,3)}
    {seq(1+(high-low)/gap).map(i=>{const n=low+i*gap;return <g key={i}>
      {line(x(n),155,x(n),171,ink)}{label(x(n),196,n,ink,Math.abs(n)>999?14:18)}</g>})}
    <path d={'M '+x(a)+' 150 Q '+(x(a)+x(end))/2+' 4 '+x(end)+' 150'} stroke={color} fill="none" strokeWidth="4" strokeDasharray={s.step?'':'7 6'}/>
    <circle cx={x(a)} cy="162" r="8" fill={s.focus===0?amber:violet}/>
    {label(x(a),232,a,violet)}
    {b!==0&&<path d={'M '+(x(end)-7)+' 143 h14 l-7 12Z'} fill={color}/>}
    {s.step===2&&label(x(end),131,end,color)}
  </>
}
function Fractions({s,lang}:Props){
  const [a,b,c,d]=s.spec.values,k=b*d/gcd(b,d),n=a*k/b+c*k/d
  const compare=s.spec.objective==='common'||s.spec.objective==='equiv'
  const relation=a*d===b*c?'=':a*d<b*c?'<':'>'
  return <>
    {[[a,b],[c,d]].map(([p,q],i)=>{
      const y=55+88*i,color=s.focus>>1===i?amber:i?green:violet
      return <g key={i}>
        <circle cx="69" cy={y} r="32" fill="#ecefff" stroke={faint}/>
        <circle cx="69" cy={y} r="16" stroke={color} fill="none" strokeWidth="32" pathLength="1"
          strokeDasharray={p/q+' 1'} transform={'rotate(-90 69 '+y+')'}/>
        {seq(q).map(j=><g key={j}>
          {line(69,y,69+32*Math.sin(2*Math.PI*j/q),y-32*Math.cos(2*Math.PI*j/q),'white',1)}
          <rect x={127+j*303/q} y={y-18} width={303/q-1} height="36" rx="2" fill={j<p?color:faint}/>
        </g>)}
        {label(489,y+6,p+'/'+q,color)}
      </g>
    })}
    {label(280,207,visualText[lang].equivalent+' · '+a+'/'+b+' = '+(2*a)+'/'+(2*b),violet,17)}
    {label(280,241,compare?
      (s.step?a*k/b+'/'+k:a+'/'+b)+'  '+(s.step===2?relation:'?')+'  '+(s.step?c*k/d+'/'+k:c+'/'+d):
      s.step===0?a+'/'+b+' + '+c+'/'+d+' = ?':(a*k/b)+'/'+k+' + '+(c*k/d)+'/'+k+' = '+(s.step===2?rational(n,k):'?'))}
  </>
}
function ArrayLab({s}:Props){
  const [a,b]=s.spec.values,div=s.spec.objective==='divide'
  const r=div?b:a,c=div?a/b:b
  const [rows,cols]=s.alternate?[c,r]:[r,c]
  const u=Math.min(40,400/cols,166/rows)
  const dense=rows*cols>600||u<5
  const w=dense?400:cols*u,h=dense?152:rows*u
  const x=280-w/2,y=112-h/2
  return <>
    {dense?<><rect x={x} y={y} width={w} height={h} fill="#e1dcff"/>
      <rect x={x} y={y} width={w} height={Math.max(0.01,h/rows)} fill={green}/>
      {label(280,118,rows+' × '+cols,violet,30)}</>:
      seq(rows*cols).map(i=><rect key={i} x={x+(i%cols)*u+1} y={y+Math.floor(i/cols)*u+1}
        width={u-2} height={u-2} rx={u/5} fill={(s.focus===1?i%cols===0:i<cols)?green:violet} opacity={s.step||i<cols?1:.54}/>)}
    {label(280,y-9,div&&!s.step?'?':cols)}
    {label(x-34,117,rows,green,16)}
    {label(280,238,a+(div?' ÷ ':' × ')+b+' = '+(s.step===2?(div?a/b:a*b):'?'))}
  </>
}
function Place({s,lang}:Props){
  const dec=(n:number)=>(n/100).toFixed(2).replace('.',lang==='en'?'.':',')
  const [a,b]=s.spec.values
  const digits=(n:number,p:number)=>Math.floor(n/p)%10
  return <>
    {[10000,1000,100,10,1].map((p,i)=>{
      const x=68+i*106,n=s.step===0?digits(a,p)+digits(b,p):digits(a+b,p)
      return <g key={i}>{label(x,30,String(p/100).replace('.',lang==='en'?'.':','),ink,17)}
        <rect x={x-47} y="43" width="94" height="130" rx="12" fill="#e9ebfb"/>
        {seq(n).map(j=><rect key={j} x={x-36+j%4*19} y={146-Math.floor(j/4)*22} width="16" height="17" rx="3"
          fill={s.step===0&&j>=digits(a,p)?green:violet}/>)}
        {label(x,198,n,n>=10?amber:ink)}
      </g>
    })}
    {label(280,242,dec(a)+' + '+dec(b)+' = '+(s.step===2?dec(a+b):'?'))}
  </>
}
function Balance({s}:Props){
  const [a,b,c]=s.spec.values
  const left=s.step===2?'x':a+'x'+(s.step?'':' '+sign(b))
  const right=s.step===2?rational(c-b,a):s.step?c-b:c
  return <>
    <path d="M248 208 L280 76 L312 208Z" fill="#c8c0ff"/>
    {line(80,76,480,76,violet,7)}<circle cx="280" cy="76" r="10" fill={violet}/>
    {[125,435].map((x,i)=><g key={x}>
      {line(x,77,x-81,165,ink)}{line(x,77,x+81,165,ink)}
      <rect x={x-78} y="120" width="156" height="44" rx="12" fill={i?'#d2f3ea':'#e6e1ff'}/>
      {label(x,149,i?right:left,i?green:violet,23)}
      {line(x-85,166,x+85,166,ink,6)}
      {label(x,44,s.step===0?sign(-b):s.step===1?'÷ '+a:'✓',green)}
    </g>)}
    {label(280,238,left+' = '+right)}
  </>
}
function Geometry({s}:Props){
  const [a,b,tri]=s.spec.values,u=Math.min(348/a,146/b),w=u*a,h=u*b,x=280-w/2,y=110-h/2
  const length=Math.sqrt(a*a+b*b)
  const p=tri?(Number.isInteger(length)?a+b+length:(a+b)+' + √'+(a*a+b*b)):2*(a+b)
  return <>
    <rect x={x} y={y} width={w} height={h} stroke={faint} fill="none" strokeDasharray="5 4"/>
    <polygon points={x+','+y+' '+x+','+(y+h)+' '+(x+w)+','+(y+h)+(tri?'':' '+(x+w)+','+y)}
      fill="#dcd6ff" stroke={violet} strokeWidth="3"/>
    {!tri&&seq(a-1).map(i=><g key={i}>{line(x+(i+1)*u,y,x+(i+1)*u,y+h,'white',1)}</g>)}
    {!tri&&seq(b-1).map(i=><g key={i}>{line(x,y+(i+1)*u,x+w,y+(i+1)*u,'white',1)}</g>)}
    {s.step>0&&line(x,y,x+w,y+h,green,2)}
    {label(x-24,116,b)}{label(280,y+h+24,a)}
    {label(280,243,'A = '+(s.step===2?rational(a*b,1+tri):a+' × '+b+(tri?' ÷ 2':''))+'     P = '+(s.step===2?p:'?'))}
  </>
}
function Plane({s}:Props){
  const [a,b,c]=s.spec.values,turn=s.spec.kind==='rotation'
  const [x,y]=turn?rotate(a,b,c):[c,a*c+b]
  const m=Math.max(4,Math.abs(x),Math.abs(y),Math.abs(b),turn?Math.abs(a):0)+1
  const u=94/m,X=(n:number)=>280+n*u,Y=(n:number)=>114-n*u
  const p=turn?a:0,q=b,step=Math.max(1,Math.ceil(m/8))
  const ends=a===0?[-m,m]:[(-m-b)/a,(m-b)/a].sort((l,r)=>l-r)
  const start=Math.max(-m,ends[0]),end=Math.min(m,ends[1])
  return <>
    {seq(Math.floor(m/step)*2+1).map(i=>{const n=(i-Math.floor(m/step))*step;return <g key={i}>
      {line(X(n),20,X(n),208,faint,1)}{line(X(-m),Y(n),X(m),Y(n),faint,1)}</g>})}
    {line(157,114,403,114,ink)}{line(280,12,280,215,ink)}
    {label(420,120,'x')}{label(295,22,'y')}{label(267,132,0,ink,14)}
    {turn?line(280,114,X(p),Y(q),violet,4):line(X(start),Y(b+a*start),X(end),Y(b+a*end),violet,3)}
    <circle cx={X(p)} cy={Y(q)} r="6" fill={violet}/>
    {s.step>0&&<>{line(turn?280:X(x),114,X(x),Y(y),green,3)}<circle cx={X(x)} cy={Y(y)} r="6" fill={green}/></>}
    {label(280,246,(turn?'('+a+', '+b+') '+(c===1?'↻':'↺')+' 90°':'y = '+a+'x '+sign(b)+'   ·   x = '+x)+'   →   '+(s.step===2?'('+x+', '+y+')':'?'))}
  </>
}
function Pattern({s}:Props){
  const [a,b]=s.spec.values,nums=seq(4).map(i=>a+i*b)
  const min=Math.min(...nums,0),max=Math.max(...nums,1)
  const y=(n:number)=>171-(n-min)*125/(max-min)
  return <>
    {line(40,y(0),520,y(0),ink)}
    {nums.map((n,i)=>{const x=85+130*i;return <g key={i}>
      {i<3&&label(x+65,26,sign(b),green)}
      {(i<3||s.step===2)&&<rect x={x-32} y={Math.min(y(n),y(0))} width="64" height={Math.abs(y(n)-y(0))} rx="5" fill={i===3?green:violet}/>}
      {label(x,210,i<3||s.step===2?n:'?',i===3?green:ink,24)}
    </g>})}
    {s.step>0&&label(280,246,nums[2]+' '+sign(b)+' = '+(s.step===2?nums[3]:'?'))}
  </>
}
function Paths({s,path,lang}:Props){
  const v=s.spec.values,t=visualText[lang]
  if(v.length===2){
    const [a,b]=v,u=Math.min(400/a,160/b),X=(n:number)=>280+(n-a/2)*u,Y=(n:number)=>110+(n-b/2)*u
    return <>
      {seq(a+1).map(n=><g key={n}>{line(X(n),Y(0),X(n),Y(b),faint,4)}</g>)}
      {seq(b+1).map(n=><g key={n}>{line(X(0),Y(n),X(a),Y(n),faint,4)}</g>)}
      {seq((a+1)*(b+1)).map(i=><circle key={i} cx={X(i%(a+1))} cy={Y(Math.floor(i/(a+1)))} r="4" fill="#a8afd1"/>)}
      {s.step===2&&<polyline points={X(0)+','+Y(0)+' '+X(a)+','+Y(0)+' '+X(a)+','+Y(b)} stroke={green} strokeWidth="5" fill="none"/>}
      <polyline points={path.map(([x,y])=>X(x)+','+Y(y)).join(' ')} fill="none" stroke={violet} strokeWidth="5"/>
      <circle cx={X(a)} cy={Y(b)} r="9" fill={green}/>
      <circle cx={X(path.at(-1)![0])} cy={Y(path.at(-1)![1])} r="8" fill={violet}/>
      {label(X(0)-24,Y(0)+6,'A')}{label(X(a)+24,Y(b)+6,'B')}
      {label(280,241,t.moves+' '+(path.length-1)+'   ·   '+t.minimum+' '+(s.step===2?a+b:'?'))}
    </>
  }
  const {width,totals,min}=best(v)
  return <>{totals.map((total,i)=>{
    const y=52+73*i
    return <g key={i}>{label(38,y+6,'ABC'[i])}
      {seq(width).map(j=><g key={j}><rect x={66+j*390/width} y={y-23} width={390/width-5} height="46" rx="9" fill={total===min&&s.step===2?'#b4efda':'#e4dfff'}/>
        {label(63+(j+.5)*390/width,y+6,v[i*width+j])}</g>)}
      {label(500,y+6,s.step===2?total:'?',green)}
    </g>
  })}</>
}
export const registry:Record<Kind,(p:Props)=>ReactNode>={
  number_line:NumberLine,fraction:Fractions,array:ArrayLab,place:Place,balance:Balance,
  geometry:Geometry,coordinate:Plane,pattern:Pattern,rotation:Plane,paths:Paths
}

