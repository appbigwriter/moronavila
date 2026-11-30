// Página local do nobreak (só leitura). Os dados vêm de /api/estado e /api/historico.
#pragma once

static const char PAGINA_HTML[] = R"HTML(<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nobreak</title>
<style>
body{font-family:system-ui,sans-serif;margin:16px;background:#f6f6f4;color:#222}
h1{font-size:1.2rem;margin:0 0 12px}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:8px}
.c{background:#fff;border-radius:8px;padding:10px}
.c b{display:block;font-size:1.4rem}
.al{color:#b00020;font-weight:600}
svg{width:100%;height:140px;background:#fff;border-radius:8px;margin-top:12px}
@media(prefers-color-scheme:dark){body{background:#151515;color:#eee}.c,svg{background:#222}}
</style></head><body>
<h1>Mini nobreak <span id="id"></span></h1>
<div class="g">
<div class="c">Rede<b id="rede">-</b></div>
<div class="c">Bateria<b id="pct">-</b><span id="v"></span></div>
<div class="c">Corrente<b id="i">-</b></div>
<div class="c">Autonomia<b id="aut">-</b></div>
<div class="c">Temperatura<b id="t">-</b></div>
<div class="c">Saída<b id="saida">-</b></div>
</div>
<p id="al" class="al"></p>
<p id="teste"></p>
<svg id="h" viewBox="0 0 120 100" preserveAspectRatio="none"></svg>
<p><small>Carga da bateria (%) nas últimas 2 h, um ponto por minuto.</small></p>
<script>
function $(k){return document.getElementById(k)}
function f(x,d){return x==null?'-':Number(x).toFixed(d)}
async function at(){
 try{
  const e=await (await fetch('/api/estado')).json();
  $('id').textContent=e.id;
  $('rede').textContent=e.rede?'presente':'QUEDA';
  $('pct').textContent=f(e.bateria_pct,0)+' %';
  $('v').textContent=f(e.bateria_v,2)+' V';
  $('i').textContent=f(e.corrente_a,2)+' A';
  $('aut').textContent=e.autonomia_min==null?'-':e.autonomia_min+' min';
  $('t').textContent=f(e.temp_c,1)+' °C';
  $('saida').textContent=e.saida?'ligada':'CORTADA';
  const a=Object.keys(e.alertas||{}).filter(k=>e.alertas[k]);
  $('al').textContent=a.length?'Alertas: '+a.join(', '):'';
  $('teste').textContent=e.teste&&e.teste.ativo?'Teste de autonomia em andamento: '+Math.round(e.teste.decorrido_s/60)+' de '+Math.round(e.teste.duracao_s/60)+' min':'';
  const hs=await (await fetch('/api/historico')).json();
  const p=hs.map((x,k)=>(k*120/Math.max(hs.length-1,1)).toFixed(1)+','+(100-x.pct).toFixed(1)).join(' ');
  $('h').innerHTML='<polyline fill="none" stroke="#2a7" stroke-width="1" points="'+p+'"/>';
 }catch(err){}
}
at();setInterval(at,5000);
</script></body></html>)HTML";
