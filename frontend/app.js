const $ = id => document.getElementById(id);
let lastData = null;
let apiBase = localStorage.getItem("b3_api_url") || "https://SEU-BACKEND.onrender.com";

const money = n => n == null || !Number.isFinite(Number(n)) ? "N/D" :
  Number(n).toLocaleString("pt-BR",{style:"currency",currency:"BRL",maximumFractionDigits:2});
const pct = n => n == null || !Number.isFinite(Number(n)) ? "N/D" :
  (Number(n)*100).toLocaleString("pt-BR",{maximumFractionDigits:2})+"%";
const shortMoney = n => {
  if(n==null) return "N/D";
  const a=Math.abs(n);
  if(a>=1e9)return "R$ "+(n/1e9).toFixed(1).replace(".",",")+" bi";
  if(a>=1e6)return "R$ "+(n/1e6).toFixed(1).replace(".",",")+" mi";
  return money(n);
};
function plot(id,data,layout={}){
  if(!window.Plotly)return;
  Plotly.newPlot(id,data,{
    paper_bgcolor:"rgba(0,0,0,0)",plot_bgcolor:"rgba(0,0,0,0)",
    font:{color:"#cbd5e1",size:10},margin:{l:48,r:15,t:15,b:38},
    xaxis:{gridcolor:"#263140",zerolinecolor:"#263140"},
    yaxis:{gridcolor:"#263140",zerolinecolor:"#263140"},
    showlegend:true,legend:{orientation:"h",y:1.15,x:0},
    ...layout
  },{responsive:true,displayModeBar:false});
}
function table(headers, rows){
  return `<table><thead><tr>${headers.map(h=>`<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(x=>`<td>${x}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}
async function analyze(){
  $("error").textContent="";
  const ticker=$("ticker").value.trim().toUpperCase();
  if(!ticker){$("error").textContent="Informe um ticker.";return;}
  $("analyze").disabled=true;$("analyze").textContent="CONSULTANDO...";
  try{
    const body={
      ticker,
      wacc:Number($("wacc").value)/100,
      perpetual_growth:Number($("growth").value)/100,
      inflation:Number($("inflation").value)/100,
      margin_of_safety:Number($("mos").value)/100,
      revenue_growth_y1:Number($("g1").value)/100,
      revenue_growth_y5:Number($("g5").value)/100,
      simulations:5000
    };
    if(body.wacc<=body.perpetual_growth)throw new Error("WACC deve ser maior que o crescimento perpétuo.");
    const response=await fetch(apiBase+"/api/analyze",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    const data=await response.json();
    if(!response.ok)throw new Error(data.detail||"Erro ao consultar servidor.");
    lastData=data;render(data);
  }catch(e){$("error").textContent=e.message+" Verifique se o servidor está publicado e a URL da API está configurada.";}
  finally{$("analyze").disabled=false;$("analyze").textContent="ANALISAR";}
}
function render(d){
  $("company").textContent=`${d.name} • ${d.sector} • Atualizado ${new Date(d.updated_at).toLocaleString("pt-BR")}`;
  $("tickerLabel").textContent=d.ticker;
  $("price").textContent=money(d.price);
  $("fair").textContent=money(d.valuation.fair_value);
  $("entry").textContent=money(d.valuation.entry_price);
  $("upside").textContent=pct(d.valuation.upside);
  $("tir").textContent=pct(d.tir_nominal);
  $("tirreal").textContent=pct(d.tir_real);
  const p=d.projection;
  $("projectionTable").innerHTML=table(
    ["Ano","Receita","Cresc.","EBIT","NOPAT","CAPEX","Δ NCG","FCFF"],
    p.map(x=>[x.year,shortMoney(x.revenue),pct(x.growth),shortMoney(x.ebit),shortMoney(x.nopat),shortMoney(x.capex),shortMoney(x.nwc_change),shortMoney(x.fcff)])
  );
  $("valuationTable").innerHTML=table(["Componente","Valor"],[
    ["VP dos FCFF",money(d.valuation.pv_fcff)],
    ["Valor terminal",money(d.valuation.terminal_value)],
    ["VP do valor terminal",money(d.valuation.pv_terminal)],
    ["Enterprise Value estimado",money(d.valuation.enterprise_value)],
    ["Caixa",money(d.cash)],["Dívida bruta",money(d.debt)],
    ["Valor do patrimônio",money(d.valuation.equity_value)],
    ["Ações consideradas",Number(d.shares).toLocaleString("pt-BR")]
  ]);
  const years=p.map(x=>String(x.year));
  plot("revenueChart",[
    {x:years,y:p.map(x=>x.revenue),type:"scatter",mode:"lines+markers",name:"Receita projetada",line:{color:"#55a6ff",width:3}}
  ],{yaxis:{gridcolor:"#263140",tickformat:"~s"}});
  plot("fcffChart",[
    {x:years,y:p.map(x=>x.fcff),type:"bar",name:"FCFF",marker:{color:"#27d6a0"}},
    {x:years,y:p.map(x=>x.discounted_fcff),type:"scatter",mode:"lines+markers",name:"FCFF descontado",line:{color:"#ffb454",width:2}}
  ],{yaxis:{gridcolor:"#263140",tickformat:"~s"}});
  const mc=d.monte_carlo;
  plot("mcChart",[
    {x:mc.values,type:"histogram",nbinsx:45,name:"Distribuição",marker:{color:"#438fe0"}},
  ],{xaxis:{gridcolor:"#263140",title:"Valor justo por ação (R$)"},shapes:[
    {type:"line",x0:d.price,x1:d.price,y0:0,y1:1,yref:"paper",line:{color:"#ff647c",width:3,dash:"dash"}},
    {type:"line",x0:mc.median,x1:mc.median,y0:0,y1:1,yref:"paper",line:{color:"#27d6a0",width:3}},
    {type:"line",x0:mc.p10,x1:mc.p10,y0:0,y1:1,yref:"paper",line:{color:"#ffb454",width:2,dash:"dot"}},
    {type:"line",x0:mc.p90,x1:mc.p90,y0:0,y1:1,yref:"paper",line:{color:"#ae8cff",width:2,dash:"dot"}}
  ],annotations:[
    {x:d.price,y:1,yref:"paper",text:"Atual",showarrow:false,font:{color:"#ff647c"}},
    {x:mc.median,y:.90,yref:"paper",text:"Mediana",showarrow:false,font:{color:"#27d6a0"}},
    {x:mc.p10,y:.80,yref:"paper",text:"P10",showarrow:false,font:{color:"#ffb454"}},
    {x:mc.p90,y:.70,yref:"paper",text:"P90",showarrow:false,font:{color:"#ae8cff"}}
  ]});
  plot("tirChart",[
    {x:["TIR nominal","Inflação","TIR real"],y:[d.tir_nominal==null?0:d.tir_nominal*100,d.inflation*100,d.tir_real==null?0:d.tir_real*100],type:"bar",marker:{color:["#438fe0","#ffb454","#27d6a0"]},text:[pct(d.tir_nominal),pct(d.inflation),pct(d.tir_real)],textposition:"outside"}
  ],{yaxis:{gridcolor:"#263140",ticksuffix:"%"}});
  plot("scenarioChart",[
    {x:["Pessimista","Base","Otimista"],y:[d.scenarios.bear/d.shares,d.scenarios.base/d.shares,d.scenarios.bull/d.shares],type:"bar",marker:{color:["#ff647c","#438fe0","#27d6a0"]},name:"Valor por ação"}
  ],{yaxis:{gridcolor:"#263140",tickprefix:"R$ "}});
  plot("priceChart",[
    {x:d.price_history.map(x=>x.date),y:d.price_history.map(x=>x.price),type:"scatter",mode:"lines",name:"Cotação",line:{color:"#55a6ff",width:2}}
  ],{yaxis:{gridcolor:"#263140",tickprefix:"R$ "}});
  $("updated").textContent="Fonte: "+d.source_note+" • Atualizado "+new Date(d.updated_at).toLocaleString("pt-BR");
}
$("analyze").addEventListener("click",analyze);
$("ticker").addEventListener("keydown",e=>{if(e.key==="Enter")analyze();});
$("print").addEventListener("click",()=>window.print());
$("csv").addEventListener("click",()=>{
  if(!lastData)return;
  const cols=["year","revenue","growth","ebit","nopat","da","capex","nwc_change","fcff","discounted_fcff"];
  const csv=[cols.join(";"),...lastData.projection.map(r=>cols.map(k=>r[k]).join(";"))].join("\n");
  const blob=new Blob(["\ufeff"+csv],{type:"text/csv;charset=utf-8"});
  const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download=`B3PRO_${lastData.ticker}_projecao.csv`;a.click();URL.revokeObjectURL(a.href);
});
if("serviceWorker" in navigator)window.addEventListener("load",()=>navigator.serviceWorker.register("./sw.js"));
