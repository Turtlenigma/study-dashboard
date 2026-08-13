#!/usr/bin/env python3
"""Build a self-contained body-recomposition progress chart from body-comp.json.
Weekly-smoothed by default (Catmull-Rom), with a Daily toggle and a ±1 SD band
on the single-series weight chart."""
from config import DASHBOARD_DATA
import json
from pathlib import Path

VAULT = Path(DASHBOARD_DATA)
SRC = VAULT / "data/body-comp.json"
OUT = VAULT / "data/bodycomp-divergence.html"

d = json.loads(SRC.read_text())
DATA_JSON = json.dumps(d["series"], separators=(",", ":"))
SUMM_JSON = json.dumps(d["summary"], separators=(",", ":"))

html = r"""<div class="viz-root">
<style>
.viz-root{
  color-scheme:dark;
  /* The dashboard's design tokens, written as LITERALS rather than var()
     references, for two reasons. (1) This fragment is also emitted as a
     standalone file that opens with no stylesheet behind it, where a var()
     reference would resolve to nothing and black the element out. (2) A local
     `--muted: var(--muted)` is a self-referential cycle, which does the same
     thing with no typo to spot. Values mirror static/style.css — keep in sync. */
  /* DERIVED literals — generated from the dashboard's OKLCH ramp (D16), not a
     second palette. This fragment is also emitted standalone with no stylesheet
     behind it, hence hex. Regenerate via the ramp if the tokens move. */
  --surface-1:#1b2027; --page:#0d1219;
  --text-primary:#dbdee2; --text-secondary:#8e9298; --muted:#8e9298;
  --grid:#292e35; --baseline:#8e9298; --border:#292e35;
  --good:#5c9eff;
  /* Series (Rothschild's set): three peers at equal L/C, hue-only separation;
     water demoted to the noise floor its own ±1 SD band already shows. */
  --s-weight:#73b6fa; --s-fat:#ce99e5; --s-muscle:#5bc99e; --s-water:#6d7c8c;
  --s-pratio:#5c9eff;
  font-family:system-ui,-apple-system,"Segoe UI",sans-serif;
  color:var(--text-primary); background:var(--page);
  max-width:100%; margin:0 auto; padding:0;
  font-variant-numeric:tabular-nums;
}
.viz-root h1{font-size:24px; font-weight:700; margin:0 0 8px; letter-spacing:-0.02em;}
.viz-root .sub{color:var(--text-secondary); font-size:14px; margin:0 0 24px; line-height:1.5;}
.stat-row{display:grid; grid-template-columns:repeat(auto-fit,minmax(148px,1fr)); gap:16px; margin-bottom:24px;}
.tile{background:var(--surface-1); border:1px solid var(--border); border-radius:8px; padding:16px;}
.tile .lab{display:flex; align-items:center; gap:8px; font-size:12px; color:var(--text-secondary); margin-bottom:8px;}
.tile .dot{width:8px; height:8px; border-radius:50%; flex:none;}
.tile .val{font-size:24px; font-weight:700; letter-spacing:-0.02em; line-height:1;}
.tile .val small{font-size:12px; font-weight:400; color:var(--muted);}
.tile .delta{font-size:12px; font-weight:600; margin-top:8px;}
.tile .rate{font-size:12px; color:var(--muted); margin-top:8px;}
.tile .rate b{color:var(--text-secondary); font-weight:600;}
.card{background:var(--surface-1); border:1px solid var(--border); border-radius:8px; padding:16px; margin-bottom:16px;}
.card .hd{display:flex; justify-content:space-between; align-items:flex-start; gap:16px; flex-wrap:wrap;}
.card h2{font-size:16px; font-weight:650; margin:0 0 8px;}
.card .cap{font-size:12px; color:var(--muted); margin:0 0 8px; line-height:1.5;}
.seg{display:inline-flex; border:1px solid var(--border); border-radius:8px; overflow:hidden; flex:none; max-width:100%;}
.seg button{font:inherit; font-size:12px; font-weight:600; padding:0 16px; min-height:44px; border:0;
   background:transparent; color:var(--text-secondary); cursor:pointer; transition:filter 120ms ease;}
.seg button:active{filter:brightness(1.3);}
.seg button.on{background:#5b9dff; color:#0b1220;}
/* The four-series baseline chart is desktop-only (D17): its endpoints are
   exactly what the six stat tiles already print — the tiles ARE c1 on a phone. */
@media (max-width:719px){ .c1card{display:none} }
/* Phone scrub readout: a fixed single-line strip in the caption's slot — the
   crosshair follows the finger and nothing ever covers a mark. */
.tt.strip{position:static; opacity:1; min-width:0; max-width:none; width:100%;
  border:0; border-top:1px solid var(--border); border-radius:0; padding:8px 0 0;
  margin-top:8px; background:none; display:flex; gap:12px; overflow-x:auto;
  white-space:nowrap; font-variant-numeric:tabular-nums;}
.tt.strip:empty{display:none;}
.tt.strip .d{margin:0; flex:none;}
.tt.strip b{font-weight:650;}
.chart-wrap{position:relative;}
svg{display:block; width:100%; height:auto;}
.tt{position:absolute; pointer-events:none; opacity:0; transition:opacity .08s; background:var(--surface-1);
   border:1px solid var(--border); border-radius:8px; padding:8px; font-size:12px;
   min-width:205px; max-width:100%; z-index:5;}
.tt .d{font-weight:650; margin-bottom:8px; font-size:12px; color:var(--text-primary);}
.tt .r{display:flex; justify-content:space-between; gap:16px; margin:0; color:var(--text-secondary);}
.tt .r b{color:var(--text-primary); font-weight:600;}
.tt .r i{width:8px;height:8px;border-radius:50%;display:inline-block;margin-right:8px;}
.tt .n{color:var(--muted); font-size:12px; margin-top:8px;}
.tt .sep{border-top:1px solid var(--border); margin:8px 0;}
.two{display:grid; grid-template-columns:1fr 1fr; gap:16px;}
@media (max-width:720px){ .stat-row{grid-template-columns:repeat(2,1fr);} .two{grid-template-columns:1fr;} }
.foot{font-size:12px; color:var(--muted); line-height:1.6; margin-top:8px;}
</style>

<h1>Body recomposition &mdash; progress</h1>
<p class="sub">Beurer scale, 25 Jan &rarr; 18 Jul 2026 (87 readings). Read against the <b>25 Jan baseline</b>: fat &amp; weight <i>fall</i> below the line, muscle &amp; water <i>rise</i> above it &mdash; the natural directions. Shown as <b>weekly means</b> (smoothed) to cut the daily water-weight noise; the steeper the line, the faster the change.</p>

<div class="stat-row" id="stats"></div>

<div class="card c1card">
  <div class="hd">
    <div>
      <h2>Change from baseline &nbsp;<span style="color:var(--muted);font-weight:500">(% since 25 Jan)</span></h2>
      <p class="cap">Zero = start. Fat &amp; weight fall below the line; muscle &amp; water rise above it. <b style="color:var(--text-secondary)">Slide anywhere to read the local speed at that exact date — incl. derived fat/lean mass in kg.</b></p>
    </div>
    <div class="seg" id="seg"><button data-m="daily">Daily</button><button data-m="weekly" class="on">Weekly</button></div>
  </div>
  <div class="chart-wrap"><svg id="c1" viewBox="0 0 900 420" preserveAspectRatio="xMidYMid meet"></svg><div class="tt" id="tt1"></div></div>
</div>

<div class="two">
  <div class="card">
    <h2>Weight (kg)</h2>
    <p class="cap">Weekly mean &middot; &plusmn;1 SD band &middot; dashed 82&nbsp;kg &middot; pace <b id="pace-w" style="color:var(--s-weight)"></b></p>
    <div class="chart-wrap"><svg id="c2" viewBox="0 0 440 300" preserveAspectRatio="xMidYMid meet"></svg><div class="tt" id="tt2"></div></div>
  </div>
  <div class="card">
    <h2>Composition (%)</h2>
    <p class="cap">Weekly mean &middot; dashed 18% fat goal &middot; pace <b id="pace-c" style="color:var(--s-fat)"></b></p>
    <div class="chart-wrap"><svg id="c3" viewBox="0 0 440 300" preserveAspectRatio="xMidYMid meet"></svg><div class="tt" id="tt3"></div></div>
  </div>
</div>

<div class="card">
  <h2>Loss partitioning &mdash; fat vs lean &nbsp;<span style="color:var(--muted);font-weight:500">(p-ratio)</span></h2>
  <p class="cap">Of the weight coming off, the share that is <b>fat</b>. <b style="color:var(--good)">1.0 = every kilo lost was fat</b> (muscle fully spared); 0 = all of it was lean. Above 1.0 = losing fat <i>and</i> adding lean. Rolling &plusmn;3-week window &mdash; blank where weight held flat. <b style="color:var(--text-secondary)">Slide to read the local partition and the fat/lean/weight rates behind it.</b></p>
  <div class="chart-wrap"><svg id="c4" viewBox="0 0 900 300" preserveAspectRatio="xMidYMid meet"></svg><div class="tt" id="tt4"></div></div>
</div>

<p class="foot">Source: Beurer BIA scale export &rarr; <code>data/body-comp.json</code>. BIA body-fat % is reliable for <i>trend</i>, not absolute value &mdash; DEXA is the arbiter. Across the whole cut so far, <b>~85%</b> of the 12.6&nbsp;kg lost was fat (10.7&nbsp;kg fat, 1.9&nbsp;kg lean). Partitioning is derived from fat-mass vs weight slopes over a rolling window and needs weight to be actually falling, so near-maintenance stretches are left blank.</p>

<script>
(function(){
const DATA = __DATA__;
const SUMM = __SUMM__;
const NS="http://www.w3.org/2000/svg";
const el=(t,a)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);return e;};
const cvar=n=>getComputedStyle(document.querySelector('.viz-root')).getPropertyValue(n).trim();
const DAY=864e5;
const d0=new Date(DATA[0].date), dN=new Date(DATA[DATA.length-1].date);
const dayspan=(dN-d0)/DAY;
const fmtDate=s=>new Date(s).toLocaleDateString('en-GB',{day:'2-digit',month:'short',year:'2-digit'});
const META={weight:{color:'--s-weight',unit:' kg'},fat:{color:'--s-fat',unit:'%'},muscle:{color:'--s-muscle',unit:'%'},water:{color:'--s-water',unit:'%'}};
const KEY={weight:'weight',fat:'bodyfat',muscle:'muscle',water:'water'};
let MODE='weekly';

// ---- aggregation (mean / sd / n per bin: 7-day week or calendar month) ----
function binBy(mode){
  const bins={};
  const win=mode==='biweek'?14:7;
  DATA.forEach(p=>{const k=mode==='month'?p.date.slice(0,7):Math.floor((new Date(p.date)-d0)/(win*DAY));(bins[k]=bins[k]||[]).push(p);});
  return Object.keys(bins).map(k=>{
    const arr=bins[k];
    const mx=new Date(arr.reduce((a,p)=>a+new Date(p.date).getTime(),0)/arr.length);
    const stat=key=>{const v=arr.map(p=>p[key]);const m=v.reduce((a,b)=>a+b,0)/v.length;
      const sd=Math.sqrt(v.reduce((a,b)=>a+(b-m)*(b-m),0)/v.length);return {m,sd};};
    return {date:mx.toISOString().slice(0,10),n:arr.length,
      weight:stat('weight'),bodyfat:stat('bodyfat'),muscle:stat('muscle'),water:stat('water')};
  }).sort((a,b)=>new Date(a.date)-new Date(b.date));
}
const WK=binBy('week');
// Measured-container viewBox (D17): one SVG user unit = one CSS pixel, so 11px
// type renders at 11px and a 2px stroke is a true 2px — today's 0.72px strokes
// on a phone are the defect the series ramp is coupled to.
const PHONE=()=>matchMedia('(max-width:719px)').matches;
function sizeCharts(){
  const ph=PHONE();
  [['c1',420],['c2',ph?260:300],['c3',ph?260:300],['c4',ph?260:300]].forEach(([id,h])=>{
    const svg=document.getElementById(id);if(!svg)return;
    const w=svg.parentElement.clientWidth||340;
    svg.setAttribute('viewBox',`0 0 ${Math.round(w)} ${h}`);
    svg.style.height=h+'px';
  });
}

// ---- Catmull-Rom smooth path ----
function spline(pts){
  if(pts.length<2)return pts.length?`M ${pts[0].x} ${pts[0].y}`:'';
  let d=`M ${pts[0].x} ${pts[0].y}`;
  for(let i=0;i<pts.length-1;i++){
    const p0=pts[i-1]||pts[i],p1=pts[i],p2=pts[i+1],p3=pts[i+2]||p2;
    const c1x=p1.x+(p2.x-p0.x)/6,c1y=p1.y+(p2.y-p0.y)/6;
    const c2x=p2.x-(p3.x-p1.x)/6,c2y=p2.y-(p3.y-p1.y)/6;
    d+=` C ${c1x} ${c1y}, ${c2x} ${c2y}, ${p2.x} ${p2.y}`;
  }
  return d;
}
// least-squares slope per weekly step (rate per week)
function slope(ys){const n=ys.length;if(n<2)return 0;let sx=0,sy=0,sxx=0,sxy=0;
  for(let i=0;i<n;i++){sx+=i;sy+=ys[i];sxx+=i*i;sxy+=i*ys[i];}
  const den=n*sxx-sx*sx;return den?(n*sxy-sx*sy)/den:0;}
const sgn=v=>(v>=0?'+':'−')+Math.abs(v).toFixed(2);
function pace(k,recent){const ys=WK.map(r=>r[KEY[k]].m);return slope(recent?ys.slice(-4):ys);}
// metric getters over raw daily readings — incl. derived absolute masses (kg)
const G={weight:p=>p.weight,bodyfat:p=>p.bodyfat,muscle:p=>p.muscle,water:p=>p.water,
  leankg:p=>p.weight*(1-p.bodyfat/100),fatkg:p=>p.weight*p.bodyfat/100};
// local per-week rate at any timestamp = least-squares slope over the daily readings in a ±window
function localRate(ms,get){
  for(const winD of [10,17,25,40,60]){
    const pts=DATA.filter(p=>Math.abs(new Date(p.date).getTime()-ms)<=winD*DAY);
    if(pts.length>=2){
      let sx=0,sy=0,sxx=0,sxy=0;const n=pts.length;
      pts.forEach(p=>{const x=(new Date(p.date).getTime()-ms)/(7*DAY),y=get(p);sx+=x;sy+=y;sxx+=x*x;sxy+=x*y;});
      const den=n*sxx-sx*sx;return den?(n*sxy-sx*sy)/den:0;
    }
  }
  return 0;
}
// linear interpolation of a raw metric at any timestamp
function interpRaw(ms,get){
  const t0=new Date(DATA[0].date).getTime();
  if(ms<=t0)return get(DATA[0]);
  for(let i=1;i<DATA.length;i++){
    const t1=new Date(DATA[i].date).getTime();
    if(t1>=ms){const ta=new Date(DATA[i-1].date).getTime();const f=(ms-ta)/((t1-ta)||1);
      return get(DATA[i-1])+f*(get(DATA[i])-get(DATA[i-1]));}
  }
  return get(DATA[DATA.length-1]);
}
// least-squares weekly slopes of weight / fat-mass / lean-mass over a fixed ±PWIN-day window
const PWIN=21;
function slopesAt(ms){
  const pts=DATA.filter(p=>Math.abs(new Date(p.date).getTime()-ms)<=PWIN*DAY);
  if(pts.length<3)return null;
  const sl=get=>{let sx=0,sy=0,sxx=0,sxy=0;const n=pts.length;
    pts.forEach(p=>{const x=(new Date(p.date).getTime()-ms)/(7*DAY),y=get(p);sx+=x;sy+=y;sxx+=x*x;sxy+=x*y;});
    const den=n*sxx-sx*sx;return den?(n*sxy-sx*sy)/den:0;};
  return {rw:sl(G.weight),rf:sl(G.fatkg),rl:sl(G.leankg)};
}
// partitioning (p-ratio): fat share of weight lost. Defined only when weight is actually falling.
function rollP(ms){const s=slopesAt(ms);if(!s)return null;
  if(!(s.rw<-0.03))return {p:null,rw:s.rw,rf:s.rf,rl:s.rl};   // maintenance / gaining → undefined
  return {p:s.rf/s.rw,rw:s.rw,rf:s.rf,rl:s.rl};}
// tooltip row: local speed (bold) + interpolated value (muted)
function rrow(label,cssColor,ms,get,unit,vfmt){
  const rt=localRate(ms,get),v=interpRaw(ms,get);
  return `<div class="r"><span><i style="background:${cssColor}"></i>${label}</span><span><b>${(rt>=0?'+':'−')+Math.abs(rt).toFixed(2)}${unit}</b> <span style="color:var(--muted)">${vfmt(v)}</span></span></div>`;
}
function niceTicks(min,max,n){
  const raw=(max-min)/n,mag=Math.pow(10,Math.floor(Math.log10(raw))),norm=raw/mag;
  const step=(norm<1.5?1:norm<3?2:norm<7?5:10)*mag;
  const lo=Math.floor(min/step)*step,hi=Math.ceil(max/step)*step,out=[];
  for(let v=lo;v<=hi+1e-9;v+=step)out.push(Math.round(v*100)/100);
  return out;
}

// opts: {dates:[], series:[{short,color,y:[],disp:[]}], band:{lo:[],hi:[],color}, goals, fmtY, indexed, padZero, ml, mr, smooth, markers}
function chart(svgId,ttId,opts){
  const svg=document.getElementById(svgId);
  const vb=svg.viewBox.baseVal,W=vb.width,H=vb.height;
  const m={t:opts.mt||16,r:opts.mr,b:28,l:opts.ml};
  const pw=W-m.l-m.r,ph=H-m.t-m.b;
  svg.innerHTML='';
  let vals=[];
  opts.series.forEach(s=>s.y.forEach(v=>vals.push(v)));
  if(opts.band){opts.band.lo.forEach(v=>vals.push(v));opts.band.hi.forEach(v=>vals.push(v));}
  if(opts.goals)opts.goals.forEach(g=>vals.push(g.y));
  let mn=Math.min(...vals),mx=Math.max(...vals);
  if(opts.padZero&&mn>0)mn=0;
  const pad=(mx-mn)*0.08;mn-=pad;mx+=pad;
  const ticks=niceTicks(mn,mx,5);mn=Math.min(mn,ticks[0]);mx=Math.max(mx,ticks[ticks.length-1]);
  const Xd=s=>m.l+((new Date(s)-d0)/DAY)/dayspan*pw;
  const Y=v=>m.t+(1-(v-mn)/(mx-mn))*ph;
  ticks.forEach(tv=>{
    const y=Y(tv),zero=Math.abs(tv)<1e-9&&opts.indexed;
    svg.appendChild(el('line',{x1:m.l,x2:m.l+pw,y1:y,y2:y,stroke:zero?cvar('--baseline'):cvar('--grid'),'stroke-width':zero?1.4:1}));
    const t=el('text',{x:m.l-8,y:y+3.5,'text-anchor':'end','font-size':11,fill:cvar('--muted')});t.textContent=opts.fmtY(tv);svg.appendChild(t);
  });
  let lastM=-1;
  opts.dates.forEach(ds=>{const dt=new Date(ds);if(dt.getMonth()!==lastM){lastM=dt.getMonth();const x=Xd(ds);
    if(x>m.l+14&&x<m.l+pw-4){const t=el('text',{x,y:H-8,'text-anchor':'middle','font-size':11,fill:cvar('--muted')});
    t.textContent=dt.toLocaleDateString('en-GB',{month:'short'});svg.appendChild(t);}}});
  // band
  if(opts.band){
    const up=opts.dates.map((ds,i)=>({x:Xd(ds),y:Y(opts.band.hi[i])}));
    const dn=opts.dates.map((ds,i)=>({x:Xd(ds),y:Y(opts.band.lo[i])}));
    let d=spline(up);
    for(let i=dn.length-1;i>=0;i--)d+=` L ${dn[i].x} ${dn[i].y}`;
    d+=' Z';
    svg.appendChild(el('path',{d,fill:cvar(opts.band.color),opacity:0.14,stroke:'none'}));
  }
  // goals
  if(opts.goals)opts.goals.forEach(g=>{const y=Y(g.y);
    svg.appendChild(el('line',{x1:m.l,x2:m.l+pw,y1:y,y2:y,stroke:cvar(g.color),'stroke-width':1.3,'stroke-dasharray':'5 4',opacity:.7}));
    const t=el('text',{x:m.l+pw,y:y-5,'text-anchor':'end','font-size':10.5,fill:cvar(g.color),'font-weight':600});t.textContent=g.label;svg.appendChild(t);});
  // lines
  opts.series.forEach(s=>{
    const pts=opts.dates.map((ds,i)=>({x:Xd(ds),y:Y(s.y[i])}));
    const d=opts.smooth?spline(pts):('M '+pts.map(p=>p.x+' '+p.y).join(' L '));
    svg.appendChild(el('path',{d,fill:'none',stroke:cvar(s.color),'stroke-width':2,'stroke-linejoin':'round','stroke-linecap':'round'}));
    if(opts.markers)pts.forEach(p=>svg.appendChild(el('circle',{cx:p.x,cy:p.y,r:2.6,fill:cvar('--surface-1'),stroke:cvar(s.color),'stroke-width':1.6})));
  });
  // end labels (de-collide)
  const li=opts.dates.length-1;
  const labs=opts.series.filter(s=>s.short).map(s=>({s,y:Y(s.y[li])})).sort((a,b)=>a.y-b.y);
  for(let i=1;i<labs.length;i++)if(labs[i].y-labs[i-1].y<12.5)labs[i].y=labs[i-1].y+12.5;
  labs.forEach(o=>{const t=el('text',{x:Xd(opts.dates[li])+7,y:o.y+3.5,'font-size':11,fill:cvar(o.s.color),'font-weight':650});t.textContent=o.s.short;svg.appendChild(t);});
  // hover (desktop: floating panel) / scrub (phone: fixed strip, D17)
  const tt=document.getElementById(ttId);
  const phone=PHONE();
  tt.classList.toggle('strip',phone);
  let alt=false;   // c3 tap-to-tap: % <-> derived kg
  const cross=el('line',{stroke:cvar('--baseline'),'stroke-width':1,opacity:0});svg.appendChild(cross);
  const dots=opts.series.map(s=>{const c=el('circle',{r:4.5,fill:cvar('--surface-1'),stroke:cvar(s.color),'stroke-width':2,opacity:0});svg.appendChild(c);return c;});
  const hit=el('rect',{x:m.l,y:m.t,width:pw,height:ph,fill:'transparent'});svg.appendChild(hit);
  const wrap=svg.parentElement;
  // interpolate a plotted series (dates[] / ys[]) at any timestamp — for the sliding dots
  const dms=opts.dates.map(ds=>new Date(ds).getTime());
  function interpPlot(ms,ys){
    if(ms<=dms[0])return ys[0];
    for(let i=1;i<dms.length;i++)if(dms[i]>=ms){const f=(ms-dms[i-1])/((dms[i]-dms[i-1])||1);return ys[i-1]+f*(ys[i]-ys[i-1]);}
    return ys[ys.length-1];
  }
  function move(ev){
    const r=svg.getBoundingClientRect(),sx=(ev.clientX-r.left)/r.width*W;
    // continuous timestamp under the cursor, clamped to the data span
    const t0=d0.getTime();
    let ms=t0+((sx-m.l)/pw)*dayspan*DAY;
    ms=Math.max(dms[0],Math.min(dms[dms.length-1],ms));
    const px=m.l+((ms-t0)/DAY)/dayspan*pw;
    cross.setAttribute('x1',px);cross.setAttribute('x2',px);cross.setAttribute('y1',m.t);cross.setAttribute('y2',m.t+ph);cross.setAttribute('opacity',.5);
    opts.series.forEach((s,i)=>{dots[i].setAttribute('cx',px);dots[i].setAttribute('cy',Y(interpPlot(ms,s.y)));dots[i].setAttribute('opacity',1);});
    const dstr=fmtDate(new Date(ms).toISOString().slice(0,10));
    if(phone&&(opts.strip||opts.srows)){
      // single line, series colours, nothing covering a mark
      const body=opts.strip?opts.strip(ms,alt)
        :((alt&&opts.altSrows)||opts.srows).map(r=>{
          const v=interpRaw(ms,r.get),rt=localRate(ms,r.get);
          return `<span style="color:${cvar(r.color)}"><b>${r.fmt(v)}</b> ${(rt>=0?'+':'−')+Math.abs(rt).toFixed(2)}${r.unit}/wk</span>`;
        }).join('');
      tt.innerHTML=`<span class="d">${dstr}</span>`+body;
      tt.style.opacity=1;
      return;
    }
    tt.innerHTML=`<div class="d">${dstr}</div>${opts.rows(ms)}`;
    tt.style.opacity=1;
    const wr=wrap.getBoundingClientRect();let left=(px/W)*wr.width+12;
    if(left>wr.width-215)left=(px/W)*wr.width-tt.offsetWidth-12;
    tt.style.left=Math.max(0,left)+'px';tt.style.top=Math.max(0,(m.t/H)*wr.height)+'px';
  }
  if(phone&&opts.altSrows)hit.addEventListener('click',()=>{alt=!alt;});
  hit.addEventListener('mousemove',move);
  hit.addEventListener('mouseleave',()=>{cross.setAttribute('opacity',0);dots.forEach(c=>c.setAttribute('opacity',0));if(!phone)tt.style.opacity=0;});
  hit.addEventListener('touchmove',e=>{e.preventDefault();move(e.touches[0]);},{passive:false});
}

function tiles(){
  const map={weight:SUMM.weight,fat:SUMM.bodyfat,muscle:SUMM.muscle,water:SUMM.water};
  const names={weight:'Weight',fat:'Body fat',muscle:'Muscle',water:'Water'};
  let h='';
  for(const k of ['weight','fat','muscle','water']){
    const s=map[k],arrow=s.delta>0?'↑':'↓';
    const u=k==='weight'?' kg/wk':' %/wk';
    const rr=pace(k,true),ra=pace(k,false);
    h+=`<div class="tile"><div class="lab"><span class="dot" style="background:var(${META[k].color})"></span>${names[k]}</div>
      <div class="val">${s.current.toFixed(1)}<small>${k==='weight'?' kg':'%'}</small></div>
      <div class="delta" style="color:var(--good)">${arrow} ${Math.abs(s.delta).toFixed(1)}${k==='weight'?' kg':' pts'} <span style="color:var(--muted);font-weight:500">from ${s.start.toFixed(1)}</span></div>
      <div class="rate"><b>${sgn(rr)}${u}</b> recent · ${sgn(ra)} avg</div></div>`;
  }
  // derived absolute masses (kg) — the honest recomp read: lean is retention, not the % illusion
  const lastMs=new Date(DATA[DATA.length-1].date).getTime();
  const wks=(lastMs-new Date(DATA[0].date).getTime())/(7*DAY);
  for(const [get,name,col] of [[G.fatkg,'Fat mass','--s-fat'],[G.leankg,'Lean mass','--s-muscle']]){
    const v0=get(DATA[0]),v1=get(DATA[DATA.length-1]),d=v1-v0;
    const good=(name==='Fat mass')===(d<0);
    h+=`<div class="tile"><div class="lab"><span class="dot" style="background:var(${col})"></span>${name} <span style="color:var(--muted)">(derived)</span></div>
      <div class="val">${v1.toFixed(1)}<small> kg</small></div>
      <div class="delta" style="color:${good?'var(--good)':'var(--text-secondary)'}">${d>0?'↑':'↓'} ${Math.abs(d).toFixed(1)} kg <span style="color:var(--muted);font-weight:500">from ${v0.toFixed(1)}</span></div>
      <div class="rate"><b>${sgn(localRate(lastMs,get))} kg/wk</b> recent · ${sgn(d/wks)} avg</div></div>`;
  }
  document.getElementById('stats').innerHTML=h;
}

function build(){
  sizeCharts();
  tiles();
  const ew=document.getElementById('pace-w');if(ew)ew.textContent=sgn(pace('weight',true))+' kg/wk';
  const ec=document.getElementById('pace-c');if(ec)ec.textContent=sgn(pace('fat',true))+' %/wk';
  const agg=MODE==='weekly'?WK:null;
  const isAgg=!!agg, wk=isAgg;
  const rows=agg||DATA;
  const binword='week';
  const dates=rows.map(r=>r.date);
  const nread=isAgg?rows.map(r=>r.n):null;
  const dlabel=isAgg?rows.map(r=>'Week of '+fmtDate(r.date)):DATA.map(r=>fmtDate(r.date));
  const val=(r,k)=>isAgg?r[KEY[k]].m:r[KEY[k]];
  const b={weight:DATA[0].weight,fat:DATA[0].bodyfat,muscle:DATA[0].muscle,water:DATA[0].water};
  const imp=(r,k,sign)=>sign*(val(r,k)-b[k])/b[k]*100;

  const mk=(k,short,sign)=>({short,color:META[k].color,y:rows.map(r=>imp(r,k,sign))});
  const kg1=v=>v.toFixed(1)+' kg', pc1=v=>v.toFixed(1)+'%';
  chart('c1','tt1',{dates,indexed:true,ml:46,mr:74,smooth:wk,markers:wk,
    series:[mk('fat','Fat',1),mk('water','Water',1),mk('weight','Weight',1),mk('muscle','Muscle',1)],
    fmtY:v=>(v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(0)+'%',
    rows:ms=>rrow('Weight',cvar('--s-weight'),ms,G.weight,' kg/wk',kg1)
           +rrow('Fat',cvar('--s-fat'),ms,G.bodyfat,' %/wk',pc1)
           +rrow('Muscle',cvar('--s-muscle'),ms,G.muscle,' %/wk',pc1)
           +rrow('Water',cvar('--s-water'),ms,G.water,' %/wk',pc1)
           +`<div class="sep"></div>`
           +rrow('Fat mass',cvar('--s-fat'),ms,G.fatkg,' kg/wk',kg1)
           +rrow('Lean mass',cvar('--s-muscle'),ms,G.leankg,' kg/wk',kg1)});

  // weight kg with ±1 SD band (aggregated modes only)
  const wy=rows.map(r=>val(r,'weight'));
  const band=isAgg?{color:'--s-weight',lo:rows.map(r=>r.weight.m-r.weight.sd),hi:rows.map(r=>r.weight.m+r.weight.sd)}:null;
  chart('c2','tt2',{dates,ml:40,mr:22,smooth:wk,markers:wk,band,
    series:[{short:'',name:'Weight',color:'--s-weight',y:wy}],
    goals:[{y:82,label:'82 kg',color:'--s-weight'}],fmtY:v=>v.toFixed(0),
    srows:[{color:'--s-weight',get:G.weight,unit:' kg',fmt:kg1},
           {color:'--s-muscle',get:G.leankg,unit:' kg',fmt:kg1}],
    rows:ms=>rrow('Weight',cvar('--s-weight'),ms,G.weight,' kg/wk',kg1)
           +rrow('Lean mass',cvar('--s-muscle'),ms,G.leankg,' kg/wk',kg1)});

  const comp=(k,short)=>({short,color:META[k].color,y:rows.map(r=>val(r,k))});
  chart('c3','tt3',{dates,ml:36,mr:48,smooth:wk,markers:wk,
    series:[comp('fat','Fat'),comp('muscle','Musc'),comp('water','Water')],
    goals:[{y:18,label:'18% fat',color:'--s-fat'}],fmtY:v=>v.toFixed(0)+'%',
    /* tap-to-tap: % (share) <-> kg (derived masses) — the richest data in the
       system, reachable on the primary device for the first time */
    srows:[{color:'--s-fat',get:G.bodyfat,unit:'%',fmt:pc1},
           {color:'--s-muscle',get:G.muscle,unit:'%',fmt:pc1},
           {color:'--s-water',get:G.water,unit:'%',fmt:pc1}],
    altSrows:[{color:'--s-fat',get:G.fatkg,unit:' kg',fmt:kg1},
              {color:'--s-muscle',get:G.leankg,unit:' kg',fmt:kg1}],
    rows:ms=>rrow('Fat',cvar('--s-fat'),ms,G.bodyfat,' %/wk',pc1)
           +rrow('Muscle',cvar('--s-muscle'),ms,G.muscle,' %/wk',pc1)
           +rrow('Water',cvar('--s-water'),ms,G.water,' %/wk',pc1)});

  // loss partitioning (p-ratio): weekly-sampled rolling fat-share of weight lost
  const samp=[];
  for(let t=d0.getTime();t<=dN.getTime()+1;t+=7*DAY){
    const r=rollP(t);if(r&&r.p!=null)samp.push({date:new Date(t).toISOString().slice(0,10),p:r.p});
  }
  const clampP=v=>Math.max(-0.5,Math.min(1.5,v));
  chart('c4','tt4',{dates:samp.map(s=>s.date),indexed:true,ml:40,mr:74,smooth:true,markers:false,
    series:[{short:'Fat-share',color:'--s-pratio',y:samp.map(s=>clampP(s.p))}],
    goals:[{y:1,label:'1.0 · all fat',color:'--good'}],
    fmtY:v=>v.toFixed(1),
    strip:ms=>{const r=rollP(ms);
      if(!r||r.p==null)return `<span style="color:var(--muted)">weight ~flat — undefined</span>`;
      return `<span style="color:${cvar('--s-pratio')}"><b>${(r.p*100).toFixed(0)}%</b> fat-share</span>`
        +`<span style="color:${cvar('--s-fat')}">${sgn(r.rf)} kg/wk</span>`
        +`<span style="color:${cvar('--s-muscle')}">${sgn(r.rl)} kg/wk</span>`;},
    rows:ms=>{const r=rollP(ms);
      if(!r||r.p==null)return `<div class="r"><span style="color:var(--muted)">weight ~flat — partition undefined</span></div>`;
      return `<div class="r"><span><i style="background:${cvar('--s-pratio')}"></i>Fat share of loss</span><span><b>${(r.p*100).toFixed(0)}%</b></span></div>`
        +`<div class="sep"></div>`
        +`<div class="r"><span><i style="background:${cvar('--s-fat')}"></i>Fat rate</span><span><b>${sgn(r.rf)} kg/wk</b></span></div>`
        +`<div class="r"><span><i style="background:${cvar('--s-muscle')}"></i>Lean rate</span><span><b>${sgn(r.rl)} kg/wk</b></span></div>`
        +`<div class="r"><span><i style="background:${cvar('--s-weight')}"></i>Weight rate</span><span><b>${sgn(r.rw)} kg/wk</b></span></div>`;}});
}

document.getElementById('seg').addEventListener('click',e=>{
  const b=e.target.closest('button');if(!b)return;
  MODE=b.dataset.m;
  [...document.querySelectorAll('#seg button')].forEach(x=>x.classList.toggle('on',x===b));
  build();
});
build();
new MutationObserver(build).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
window.addEventListener('resize',()=>{clearTimeout(window._rz);window._rz=setTimeout(build,150);});
})();
</script>
</div>
"""

# 1) standalone file (data embedded) — Dropbox-synced, opens anywhere.
# It has no page around it, so it supplies the gutter the dashboard's <main>
# would otherwise give it. The partial stays at padding:0 to sit flush.
standalone = (html
              .replace("</style>", ".viz-root{padding:24px 16px 40px;}\n</style>", 1)
              .replace("__DATA__", DATA_JSON).replace("__SUMM__", SUMM_JSON))
OUT.write_text(standalone, encoding="utf-8")
print("wrote", OUT, len(standalone), "bytes")

# 2) dashboard partial (Jinja injects live data at request time)
DASH = Path("./templates/_bodycomp.html")
if DASH.parent.exists():
    dash = html.replace("__DATA__", "{{ data|safe }}").replace("__SUMM__", "{{ summ|safe }}")
    DASH.write_text(dash, encoding="utf-8")
    print("wrote", DASH, len(dash), "bytes")
