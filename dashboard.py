"""Publish the CSV-backed dashboard and its offline data copy."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
SOURCES = {'monthly': ['quotes', 'moves', 'alerts', 'peak', 'volatility', 'p95', 'risk_rank', 'close', 'vol7', 'vol30', 'vol90', 'return_pct']}


def publish():
    folder = ROOT / "data"
    extracts = {name: (folder / f"{name}.csv").read_text(encoding="utf-8-sig")
                for name in SOURCES}
    tmp = folder / "dashboard-data.tmp"
    tmp.write_text("window.dashboardCSV = " + json.dumps(extracts) + ";\n", encoding="utf-8")
    tmp.replace(folder / "dashboard-data.js")

    html = PAGE.replace("SOURCES", json.dumps(SOURCES))
    tmp = ROOT / "report.tmp"
    tmp.write_text(html, encoding="utf-8")
    tmp.replace(ROOT / "Dashboard.html")


PAGE=r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Euro payments and volatility</title><style>
*{box-sizing:border-box}body{margin:auto;max-width:1220px;padding:32px;background:#f3f5f7;color:#152f45;font:14px/1.5 system-ui;font-variant-numeric:tabular-nums}
header{background:#112e46;color:white;padding:26px 30px;border-radius:16px;box-shadow:0 6px 12px #112e4610}small{color:#8edaca;letter-spacing:2px;font-weight:650}h1{font-size:clamp(23px,3vw,34px);letter-spacing:-.8px;margin:6px 0}
#filters{display:flex;flex-wrap:wrap;gap:14px;margin:19px 0}label{font-weight:600;display:grid;gap:4px}select,input{font:inherit;background:white;border:1px solid #b5c5ce;padding:8px 14px;border-radius:7px;color:#133453;min-width:132px}
main,.cards{display:grid;gap:16px;margin-bottom:16px}main{grid-template-columns:repeat(2,minmax(0,1fr))}.cards{grid-template-columns:repeat(4,minmax(0,1fr))}
article,section{background:white;border:1px solid #dae3e9;border-radius:12px;padding:18px;overflow:auto}article{border-top:3px solid #1b887d;color:#496071}b{display:block;color:#142d46;font-size:clamp(18px,2.1vw,28px)}h2{font-size:17px;margin:0 0 16px}
.wide{grid-column:1/-1}.row{display:grid;grid-template-columns:minmax(83px,1fr) 1.5fr 86px;align-items:center;gap:10px;padding:5px 0;font-size:13px}.row strong{text-align:right}.track{background:#edf1f3;border-radius:3px;height:12px}.bar{height:100%;border-radius:3px;background:#087f77}
table{width:100%;border-collapse:collapse;white-space:nowrap}td,th{text-align:right;padding:8px;border-bottom:1px solid #e3e8ec}td:first-child,th:first-child{text-align:left}th{background:#f4f7f9;font-size:12px}tr:hover{background:#e8f6f3}footer{color:#485e70;margin:12px 0}p{margin:0;color:#435b6c}
@media(max-width:780px){body{padding:10px}main{grid-template-columns:1fr}.cards{grid-template-columns:1fr 1fr;gap:8px}article,section,header{padding:13px}select,input{max-width:210px}}
</style><body><header><small>ANALYTICS &nbsp; / &nbsp; MANAGEMENT INFORMATION</small><h1>Euro payments and volatility</h1>ECB reference rates and illustrative weekday payment costs</header>
<div id="filters"></div><div class="cards" id="cards"></div><main id="panels"></main><footer id="notes"></footer>
<script>
const sources=SOURCES;

// Local pages cannot reliably fetch adjacent CSV files.
function offlineData(){
  return new Promise((resolve,reject)=>{
    const script=document.createElement('script');
    script.src='data/dashboard-data.js';
    script.onload=()=>resolve(window.dashboardCSV);
    script.onerror=()=>reject(new Error('Run python dashboard.py to rebuild data/dashboard-data.js.'));
    document.head.appendChild(script);
  });
}

function parseCSV(text,name,numeric){
  const rows=[];
  let headers,field='',row=[],quoted=false;
  text=text.replace(/^\uFEFF/,'');
  for(let i=0;i<=text.length;i++){
    const c=text[i]??'\n';
    if(c==='"'){
      if(quoted && text[i+1]==='"'){ field+='"'; i++; }
      else quoted=!quoted;
    }else if(!quoted && (c===',' || c==='\n' || c==='\r')){
      row.push(field);
      field='';
      if(c===',') continue;
      if(!headers) headers=row;
      else if(row.length>1 || row[0]!==''){
        if(row.length!==headers.length) throw new Error('Invalid row in '+name+'.csv');
        const record={};
        headers.forEach((key,j)=>{
          const value=row[j];
          // Match the original dashboard's ten-decimal precision.
          record[key]=value===''?null:numeric.includes(key)?Math.sign(+value)*Math.round(Math.abs(+value)*1e10)/1e10:value;
          if(numeric.includes(key) && !Number.isFinite(record[key]) && !(value==='' && ['risk_rank','return_pct'].includes(key)))
            throw new Error('Invalid '+key+' in '+name+'.csv');
        });
        rows.push(record);
      }
      row=[];
    }else field+=c;
  }
  if(quoted || numeric.some(key=>!headers.includes(key))) throw new Error('Invalid '+name+'.csv');
  return rows;
}

async function loadData(){
  const local=location.protocol==='file:'?await offlineData():null;
  const entries=await Promise.all(Object.entries(sources).map(async ([name,numeric])=>{
    let text;
    if(local) text=local[name];
    else{
      const response=await fetch('data/'+name+'.csv',{cache:'no-store'});
      if(!response.ok) throw new Error('Cannot load data/'+name+'.csv');
      text=await response.text();
    }
    return [name,parseCSV(text,name,numeric)];
  }));
  return Object.fromEntries(entries);
}

function render(data){
const $=id=>document.getElementById(id),get=id=>$(id).value;
const esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const num=(n,d=0)=>n==null||!Number.isFinite(+n)?'—':(+n).toLocaleString('en-US',{maximumFractionDigits:d,minimumFractionDigits:d}),pct=n=>n==null||!Number.isFinite(n)?'—':num(n*100,2)+'%',sum=(xs,k)=>xs.reduce((v,r)=>v+r[k],0);
const uniq=(xs,k)=>[...new Set(xs.map(r=>r[k]))].sort();
function pick(id,title,vals,def){$('filters').insertAdjacentHTML('beforeend','<label>'+title+'<select id="'+id+'">'+vals.map(x=>'<option '+(x==def?'selected':'')+'>'+esc(x)+'</option>').join('')+'</select></label>')}
function cards(items){$('panels').innerHTML='';$('cards').innerHTML=items.map(([t,v])=>'<article>'+t+'<b>'+esc(v)+'</b></article>').join('')}
function panel(t,body,wide=false){$('panels').insertAdjacentHTML('beforeend','<section class="'+(wide?'wide':'')+'"><h2>'+esc(t)+'</h2>'+body+'</section>')}
function table(t,labels,rows){panel(t,'<table><thead><tr>'+labels.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table>',true)}
function bars(t,rows,fmt=num){let max=Math.max(1e-10,...rows.map(r=>r[1]).filter(Number.isFinite));panel(t,rows.map(([k,v])=>'<div class="row"><span>'+esc(k)+'</span><div class="track"><div class="bar" style="width:'+(Number.isFinite(v)?100*v/max:0)+'%"></div></div><strong>'+fmt(v)+'</strong></div>').join(''))}
const m=data.monthly,months=uniq(m,'month');
pick('period','Reporting month',months,months.at(-1));pick('cur','Payout currency',['USD','GBP','JPY'],'USD');
$('filters').insertAdjacentHTML('beforeend','<label>Send budget in EUR<input id="amount" type="number" value="1000" min="0" max="10000000"></label>');
function draw(){
 const r=m.filter(x=>x.month===get('period')),x=r.find(y=>y.currency===get('cur')),a=+get('amount');
 cards([['Reference date',x.date],['EUR / '+x.currency,num(x.close,5)],['Change since last month-end',pct(x.return_pct)],['Moves ≥ 1% in month',num(sum(r,'alerts'))]]);
 bars('30-day volatility by currency',r.map(y=>[y.currency,y.vol30]),pct);
 bars('EUR / '+x.currency+' daily volatility',[7,30,90].map(n=>[n+' days',x['vol'+n]]),pct);
 table('End-of-period comparison',['Currency','Rate per EUR','Monthly change','7 days','30 days','90 days','Valid moves','Coverage'],r.map(y=>[y.currency,num(y.close,5),pct(y.return_pct),pct(y.vol7),pct(y.vol30),pct(y.vol90),y.moves,y.coverage]));
 if(a>=2.06&&a<=10000000)table('Illustrative payout in '+x.currency+' for a fixed EUR budget',['Scenario','Fee in EUR','Converted EUR','Recipient amount'],[['PayPal',.03*a+1.99],['Wise',.005*a],['Revolut',a<=1000?0:null]].map(([k,f])=>[k,...(f===null?['Outside example','—','—']:[num(f,2),num(a-f,2),num((a-f)*x.close,2)])]));
 else panel('Budget','Enter an amount between 2.06 and 10,000,000 EUR.',true);
 $('notes').textContent='Source: ECB reference rates. Calendar windows use available daily returns. Fees follow the original weekday assumptions and are deducted from the budget. The zero-fee example assumes an unused allowance up to €1,000. These are illustrative payouts.';
}
$('filters').addEventListener('change',draw);draw();
}
loadData().then(render).catch(error=>{
  document.getElementById('notes').textContent='Unable to load dashboard. '+error.message;
});
</script></body></html>"""
if __name__=="__main__":
    publish()