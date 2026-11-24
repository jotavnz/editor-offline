/* Editor Offline · maqueta v2. Vanilla JS, sin red. Todo es simulado. */
(function(){
"use strict";
var NAMES=["Espacio de trabajo","Biblioteca","Nuevo video","Procesando","Editor","Cortes","Subtítulos y textos","Revisión","Exportar","Estilos","Ajustes y modelos"];
var STATES=[["normal","Normal",0],["ruta","1 · Carpeta del espacio no encontrada",1],["empty","2 · Biblioteca vacía (primer uso)",2],["clip","3 · Clip cargado",3],["badfile","3 · Archivo que no es video",3],["model","3 y 11 · Falta un modelo",3],["disk","3 y 9 · Disco lleno",9],["fail","4 · Falló el procesamiento",4],["gpu","4, 9 y 11 · Falló la GPU, siguió la CPU",4],["block","8 · Revisión con un error que bloquea",8]];
var WS={
 agency:{name:"Barketing Media",proj:"reseña-producto-01",nom:"reseña-producto-01",clients:["Cliente Demo A","Cliente Demo B"],cliLbl:"Cliente",slug:"clientes\\cliente-demo-a",total:24,
  styles:[["Base Barketing","Programa","Cortes sin silencios + subtítulos palabra por palabra. Sin datos de clientes.",["Reseña hablada","POV","Producto con gancho"],1],["Estilo casa A","Agencia","Variante de la casa para series de reseñas.",["Reseña hablada"],1],["Estilo cliente demo A","Cliente","Colores y tipografía del cliente de ejemplo.",["Producto con gancho"],1]]},
 fcb:{name:"Oficina FCB",proj:"reseña-frasco-01",nom:"reseña-frasco-02",clients:["Marca A","Marca B"],cliLbl:"Marca",slug:"marcas\\marca-a",total:31,
  styles:[["Estilo oficina A","Marca","Formatos medidos de la oficina; marcas con mayúscula.",["Reseña hablada","Clones con frascos","Torneo VS","Reto"],1],["Estilo oficina B","Marca","En preparación: faltan referencias.",["Producto con gancho"],0]]}
};
var SHORT=["Espacio","Biblioteca","Nuevo video","Procesando","Editor","Cortes","Subtítulos","Revisión","Exportar","Estilos","Ajustes"];
var cur="agency", st="normal", first=true;
var vids={
 agency:[["Cliente Demo A",[["reseña-producto-01","Borrador","20-nov","Reseña hablada","1:18",["#41536b","#1b2430"]],["unboxing-03","Exportado","18-nov","Unboxing","0:44",["#6b4a41","#2a1b18"]],["pov-playa-02","Revisado","17-nov","POV","0:31",["#3f6a6b","#142a2b"]]]],["Cliente Demo B",[["producto-gancho-05","Sin editar","22-nov","Producto con gancho","0:52",["#5b416b","#21182a"]],["reseña-producto-04","Exportado","15-nov","Reseña hablada","1:05",["#416b4b","#16261a"]]]]],
 fcb:[["Marca A",[["reseña-frasco-01","Borrador","21-nov","Reseña hablada","1:18",["#6b5a41","#2a2218"]],["clones-vs-02","Exportado","19-nov","Clones con frascos","0:58",["#41536b","#1b2430"]],["torneo-03","Revisado","16-nov","Torneo VS","1:12",["#6b4149","#2a1619"]]]],["Marca B",[["producto-gancho-01","Sin editar","22-nov","Producto con gancho","0:40",["#4a416b","#1b182a"]]]]]
};
var chipCls={"Borrador":"warn","Exportado":"ok","Revisado":"acc","Sin editar":""};
var nextOf={"Sin editar":["Procesar",4],"Borrador":["Revisar",8],"Revisado":["Exportar",9],"Exportado":["Abrir",5]};
var RM=matchMedia("(prefers-reduced-motion:reduce)").matches;

function $(s,r){return (r||document).querySelector(s)}
function $$(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s))}
function el(t,c,h){var e=document.createElement(t);if(c)e.className=c;if(h!=null)e.innerHTML=h;return e}
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function fmtT(t){t=Math.max(0,Math.floor(t+1e-6));return Math.floor(t/60)+":"+("0"+(t%60)).slice(-2)}
function fmtD(t){var s=Math.floor(t),d=Math.round((t-s)*10);if(d>=10){s++;d=0}return Math.floor(s/60)+":"+("0"+(s%60)).slice(-2)+","+d}
function num1(x){return (Math.round(x*10)/10).toString().replace(".",",")}
function slug(s){return s.normalize("NFD").replace(/[̀-ͯ]/g,"").toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-+|-+$/g,"")}

/* ---------- avisos, aviso breve y lector de pantalla ---------- */
var live=$("#live"),toastEl=$("#toast"),toastT=null;
function announce(m){live.textContent="";setTimeout(function(){live.textContent=m},30)}
function toast(m){toastEl.textContent=m;toastEl.hidden=false;clearTimeout(toastT);toastT=setTimeout(function(){toastEl.hidden=true},4200)}

/* ---------- grupos de radio y pestañas con flechas ---------- */
function radio(group,onChange){
  var items=$$("[role=radio]",group);
  function tab(){var c=items.filter(function(x){return x.getAttribute("aria-checked")==="true"})[0]||items[0];items.forEach(function(x){x.tabIndex=x===c?0:-1})}
  function sel(it,focus){items.forEach(function(x){x.setAttribute("aria-checked",x===it?"true":"false")});tab();if(focus)it.focus();if(onChange)onChange(it)}
  items.forEach(function(it){it.addEventListener("click",function(){sel(it,false)})});
  group.addEventListener("keydown",function(e){
    var i=items.indexOf(document.activeElement);if(i<0)return;var n=null;
    if(e.key==="ArrowRight"||e.key==="ArrowDown")n=items[(i+1)%items.length];
    else if(e.key==="ArrowLeft"||e.key==="ArrowUp")n=items[(i-1+items.length)%items.length];
    else if(e.key==="Home")n=items[0];else if(e.key==="End")n=items[items.length-1];
    if(n){e.preventDefault();sel(n,true)}
  });
  tab();
  return {select:function(it){sel(it,false)},clear:function(){items.forEach(function(x){x.setAttribute("aria-checked","false")});tab()}};
}
function tabs(list,onChange){
  var items=$$("[role=tab]",list);
  function act(it,focus){items.forEach(function(x){var on=x===it;x.setAttribute("aria-selected",on);x.tabIndex=on?0:-1});if(focus)it.focus();onChange(it)}
  items.forEach(function(it){it.addEventListener("click",function(){act(it,false)})});
  list.addEventListener("keydown",function(e){
    var i=items.indexOf(document.activeElement);if(i<0)return;var n=null;
    if(e.key==="ArrowRight")n=items[(i+1)%items.length];else if(e.key==="ArrowLeft")n=items[(i-1+items.length)%items.length];
    else if(e.key==="Home")n=items[0];else if(e.key==="End")n=items[items.length-1];
    if(n){e.preventDefault();act(n,true)}
  });
  return {set:function(k){act(items.filter(function(x){return x.dataset.pv===k})[0],false)}};
}

/* ---------- ruta del video (Clips > Edición > Revisión > Exportar) ---------- */
var FLOW=["Clips","Edición automática","Revisión","Exportar"];
$$("[data-flow]").forEach(function(c){
  var n=+c.dataset.flow,ol=el("ol","flow");ol.setAttribute("aria-label","Ruta del video");
  FLOW.forEach(function(f,i){
    var li=el("li",i+1<n?"done":"",'<b aria-hidden="true">'+(i+1<n?"✓":(i+1))+"</b>"+f+(i+1<n?'<span class="sr"> (hecho)</span>':""));
    if(i+1===n)li.setAttribute("aria-current","step");ol.appendChild(li)});
  c.appendChild(ol);
});

/* ---------- navegación ---------- */
var demo=$("#demo"),stSel=$("#stSel");
NAMES.forEach(function(n,i){var b=el("button","",(i+1)+" · "+SHORT[i]);b.title=n;b.dataset.go=i+1;demo.insertBefore(b,$(".stsel",demo))});
STATES.forEach(function(s){stSel.appendChild(el("option","",s[1])).value=s[0]});
stSel.addEventListener("change",function(){var s=STATES.filter(function(x){return x[0]===stSel.value})[0];var n=s[2]||curScreen;go(n,s[0])});
var screenOf={1:"s1",2:"s2",3:"s3",4:"s4",5:"s5",6:"s5",7:"s5",8:"s8",9:"s9",10:"s10",11:"s11"};
var curScreen=1;
function applyState(){
  $$("[data-st]").forEach(function(e){e.hidden=e.dataset.st.split(" ").indexOf(st)<0});
  $$("[data-nst]").forEach(function(e){e.hidden=e.dataset.nst.split(" ").indexOf(st)>=0});
  stSel.value=st;
  renderLib();renderSteps();renderPerf();
  $("#wcFcb").classList.toggle("off",st==="ruta");$("#fcbOpen").disabled=st==="ruta";
  $("#approve").disabled=st==="block";
  $("#expGo").disabled=st==="disk";
  var gpuOn=st==="gpu";$("#gpuTxt").textContent=gpuOn?"0 % · usa el procesador":"38 %";$("#gpuBar").setAttribute("aria-valuenow",gpuOn?0:38);$("#gpuBar i").style.width=gpuOn?"0%":"38%";
  setBad(st==="badfile"?"presupuesto.docx":null);
  if(/^(clip|model|disk)$/.test(st)&&!clips.length)clips.push({name:"clip-grabacion-a.mp4",dur:"2:04",res:"1080×1920"});
  if(/^(model|disk)$/.test(st))wi=2;
  renderClips();wizUpdate();renderSheet();
}
function go(n,state){
  n=+n;if(!screenOf[n])n=1;
  if(state){
    if(state==="paso2"){wi=1;if(!clips.length)clips.push({name:"clip-grabacion-a.mp4",dur:"2:04",res:"1080×1920"});state="normal"}
    else if(state==="paso3"){wi=2;if(!clips.length)clips.push({name:"clip-grabacion-a.mp4",dur:"2:04",res:"1080×1920"});state="normal"}
    st=state;
  }
  curScreen=n;
  $$(".screen").forEach(function(s){s.classList.remove("on")});
  $("#"+screenOf[n]).classList.add("on");
  $$("#demo button[data-go]").forEach(function(b){b.setAttribute("aria-current",String(+b.dataset.go===n))});
  $$(".topnav button").forEach(function(b){var t=+b.dataset.go;b.setAttribute("aria-current",String(t===n||(n>=4&&n<=9&&n!==3&&t===2)))});
  applyState();
  if(n===5)pview("insp");if(n===6)pview("cuts");if(n===7)pview("subs");
  if(n===9)resetExport();
  document.title=NAMES[n-1]+" · Editor Offline (maqueta)";
  try{history.replaceState(null,"","#s"+n+(st!=="normal"?":"+st:""))}catch(e){}
  fit();
  if(!first){var h=$("#"+screenOf[n]+" h1");if(h){h.setAttribute("tabindex","-1");h.focus({preventScroll:true})}}
  first=false;
}
document.addEventListener("click",function(e){
  var w=e.target.closest("[data-ws]");if(w&&w.dataset.ws&&!w.disabled){setWs(w.dataset.ws)}
  var g=e.target.closest("[data-go]");if(g&&!g.disabled&&!g.closest("#demo")||(g&&g.closest("#demo"))){var p=g.dataset.go.split(":");go(p[0],p[1])}
  var m=e.target.closest("[data-mock]");if(m&&!m.disabled)toast(m.dataset.mock);
});

/* ---------- espacio de trabajo ---------- */
function setWs(k){
  cur=k;document.body.dataset.ws=k;$("#wsName").textContent=WS[k].name;
  $$(".proj-name").forEach(function(e){e.textContent=WS[k].proj});
  var cs=$("#cli");cs.innerHTML="";WS[k].clients.forEach(function(c){cs.appendChild(el("option","",c))});
  var fc=$("#fc");fc.innerHTML="";fc.appendChild(el("option","","Todos los clientes")).value="";WS[k].clients.forEach(function(c){fc.appendChild(el("option","",c)).value=c});
  $("#cliLbl").textContent=WS[k].cliLbl;fc.setAttribute("aria-label",WS[k].cliLbl);
  $("#nom").value=WS[k].nom;nomCheck();
  $("#expPath").textContent="…\\"+WS[k].slug+"\\videos\\261123-"+slug(WS[k].proj)+"\\final\\";
  var ef=$("#expFile");if(ef)ef.textContent=slug(WS[k].proj)+".mp4";
  var ss=$("#stySel");ss.innerHTML="";WS[k].styles.forEach(function(s){if(s[4])ss.appendChild(el("option","",s[0]))});
  $("#stl").innerHTML="<option>"+WS[k].styles[0][0]+"</option>";
  renderLib();renderStyles();
}

/* ---------- biblioteca con filtros y estados ---------- */
["fq","fc","fs","fd"].forEach(function(id){$("#"+id).addEventListener("input",renderLib)});
function clearFilters(){$("#fq").value="";$("#fc").value="";$("#fs").value="";$("#fd").value="";renderLib()}
$("#fclear").addEventListener("click",clearFilters);$("#fclear2").addEventListener("click",clearFilters);
function renderLib(){
  var b=$("#libBody");b.innerHTML="";
  var total=WS[cur].total;
  if(st==="empty"){
    $("#libSub").textContent="0 videos en "+WS[cur].name;
    $("#libFilters").hidden=true;$("#libNone").hidden=true;return}
  $("#libFilters").hidden=false;
  var q=$("#fq").value.trim().toLowerCase(),c=$("#fc").value,s=$("#fs").value,d=$("#fd").value;
  var active=!!(q||c||s||d),shown=0,all=0;
  vids[cur].forEach(function(g,gi){
    all+=g[1].length;
    var items=g[1].filter(function(v){
      if(c&&g[0]!==c)return false;if(q&&v[0].toLowerCase().indexOf(q)<0)return false;if(s&&v[1]!==s)return false;
      if(d&&parseInt(v[2],10)<23-(+d))return false;return true});
    if(!items.length)return;
    shown+=items.length;
    b.appendChild(el("div","grp","<h2>"+esc(g[0])+"</h2><span class='faint'>"+items.length+(items.length===1?" video":" videos")+"</span>"));
    var gr=el("div","grid");
    items.forEach(function(v){
      var nx=nextOf[v[1]];
      var bt=el("button","vid","<span class='thumb' style='--g1:"+v[5][0]+";--g2:"+v[5][1]+"'><span class='dur mono'>"+v[4]+"</span></span><span class='nm'>"+esc(v[0])+"</span><span class='mt'>"+v[3]+" · "+v[2]+"</span><span class='chip "+chipCls[v[1]]+"'>"+v[1]+"</span><span class='nx'>"+nx[0]+" →</span>");
      bt.dataset.go=nx[1];bt.setAttribute("aria-label",v[0]+", "+v[1]+", "+v[4]+". "+nx[0]);gr.appendChild(bt)});
    if(gi===0&&!active){var a=el("button","vid add","<span><span class='plus' aria-hidden='true'>+</span><span style='display:block'>Nuevo video</span></span>");a.dataset.go=3;gr.appendChild(a)}
    b.appendChild(gr);
  });
  $("#libSub").textContent=active?shown+(shown===1?" video":" videos")+" con estos filtros":total+" videos en "+WS[cur].name+" · se muestran "+all+" de ejemplo";
  $("#fclear").hidden=!active;$("#libNone").hidden=shown>0||!active;
}

/* ---------- estilos ---------- */
function renderStyles(){
  $("#styHead").textContent="Estilos disponibles en "+WS[cur].name;
  var l=$("#styList");l.innerHTML="";
  WS[cur].styles.forEach(function(s,i){
    var prog=s[1]==="Programa",prep=!s[4];
    var c=el("div","card stycard",
     "<div class='mini'><div class='hookt'>GANCHO DE EJEMPLO</div><div class='sub' style='bottom:22%'><span>ASÍ SE</span> <em>VE</em></div></div>"+
     "<div><div class='row2'><h2>"+esc(s[0])+"</h2>"+(prep?"<span class='chip warn'>En preparación</span>":(i===0?"<span class='chip acc'>Predeterminado</span>":""))+"</div>"+
     "<div class='muted' style='margin-top:4px'>"+esc(s[2])+"</div>"+
     "<dl class='kv'><dt>Origen</dt><dd>"+s[1]+"</dd><dt>Formatos</dt><dd>"+s[3].join(", ")+"</dd><dt>Subtítulos</dt><dd>Palabra por palabra · 24 % de altura</dd><dt>Silencio máx.</dt><dd class='mono'>0,25 s</dd></dl>"+
     "<div style='display:flex;gap:8px;flex-wrap:wrap'><button class='btn sm' data-mock='Maqueta: aquí se ve el estilo aplicado a un clip de ejemplo.'"+(prep?" disabled":"")+">Ver</button><button class='btn sm' data-mock='Maqueta: aquí se crea una copia editable del estilo.'"+(prep?" disabled":"")+">Duplicar como base</button><button class='btn sm' data-mock='Maqueta: aquí se editan los valores del estilo.'"+((prog||prep)?" disabled":"")+">Editar valores</button></div>"+
     (prog?"<div class='note'>Es un estilo del programa y no se edita: duplícalo para cambiarlo.</div>":"")+(prep?"<div class='note'>Se podrá usar cuando estén las referencias.</div>":"")+"</div>");
    l.appendChild(c)});
}

/* ---------- nuevo video ---------- */
var wi=0,clips=[],mode="auto",badName=null;
var fm=[["Reseña hablada","Persona frente a cámara"],["POV","Texto de gancho sobre escena"],["Producto con gancho","Producto + texto inicial"],["Clones con frascos","Comparar dos productos"],["Torneo VS","Rondas de eliminación"],["Reto","Adivinar con contador"],["Unboxing","Abrir caja, sonido ambiente"],["Original vs dupe","Lado a lado"]];
var fh=$("#fmts");
fm.forEach(function(f,i){
  var b=el("button","fmt","<svg viewBox='0 0 120 70' aria-hidden='true'><rect x='45' y='4' width='30' height='62' rx='5' fill='none' stroke='#8a929f' stroke-width='2'/><rect x='"+(48+(i%3)*2)+"' y='"+(38+(i%3)*5)+"' width='"+(24-(i%3)*2)+"' height='6' rx='3' fill='#ffd84a'/><circle cx='60' cy='20' r='6' fill='#8a929f'/></svg><b>"+f[0]+"</b><span class='muted' style='font-size:12px'>"+f[1]+"</span>");
  b.setAttribute("role","radio");b.setAttribute("aria-checked",String(i===0));fh.appendChild(b)});
radio(fh);
radio($("#modes"),function(it){mode=it.dataset.mode;wizUpdate()});
function renderClips(){
  var l=$("#clipList");l.innerHTML="";
  clips.forEach(function(c,i){
    var li=el("li","clipitem","<span class='ic' aria-hidden='true'></span><div><b class='mono' style='font-weight:600'>"+esc(c.name)+"</b><div class='faint' style='font-size:12px'>"+c.dur+" · "+c.res+"</div></div><span class='chip ok'>✓ Listo</span><button class='btn sm ghost' aria-label='Quitar "+esc(c.name)+"'>Quitar</button>");
    $("button",li).addEventListener("click",function(){clips.splice(i,1);renderClips();wizUpdate();announce("Clip quitado");$("#pick").focus()});
    l.appendChild(li)});
  $("#clipNote").hidden=!clips.length;
}
function setBad(n){badName=n;var b=$("#badFile");b.hidden=!n;if(n)$(".t",b).textContent="No se puede usar «"+n+"»"}
function addFiles(list){
  var bad=null;
  Array.prototype.forEach.call(list,function(f){
    if(/^video\//.test(f.type)||/\.(mp4|mov|mkv|webm)$/i.test(f.name))clips.push({name:f.name,dur:"—",res:"se lee al importar"});else bad=f.name});
  setBad(bad);renderClips();wizUpdate();announce(bad?"Ese archivo no es un video":"Clip agregado");
}
var drop=$("#drop");
["dragenter","dragover"].forEach(function(ev){drop.addEventListener(ev,function(e){e.preventDefault();drop.classList.add("over")})});
["dragleave","drop"].forEach(function(ev){drop.addEventListener(ev,function(e){e.preventDefault();drop.classList.remove("over")})});
drop.addEventListener("drop",function(e){addFiles(e.dataTransfer.files)});
$("#pick").addEventListener("click",function(){$("#file").click()});
$("#file").addEventListener("change",function(e){addFiles(e.target.files);e.target.value=""});
$("#sample").addEventListener("click",function(){setBad(null);clips.push({name:"clip-grabacion-a.mp4",dur:"2:04",res:"1080×1920"});renderClips();wizUpdate();announce("Clip de ejemplo agregado")});
$("#useFast").addEventListener("click",function(){st="normal";applyState();toast("Se usará el modelo rápido solo en este video.")});
function nomCheck(){
  var v=$("#nom").value.trim(),bad=!v,n=$("#nom");
  n.setAttribute("aria-invalid",String(bad));$("#nomErr").hidden=!bad;
  $("#pathOut").textContent="…\\"+WS[cur].slug+"\\videos\\261123-"+(slug(v)||"…")+"\\";
}
$("#nom").addEventListener("input",function(){nomCheck();wizUpdate()});
function wizUpdate(){
  $$(".wpane").forEach(function(p,i){p.classList.toggle("on",i===wi)});
  $$("#steps .step").forEach(function(s,i){s.classList.toggle("on",i===wi);s.classList.toggle("done",i<wi);if(i===wi)s.setAttribute("aria-current","step");else s.removeAttribute("aria-current")});
  var has=clips.length>0,nameOk=$("#nom").value.trim().length>0,blocked=st==="model"||st==="disk";
  $("#wBack").disabled=wi===0;$("#wNext").hidden=wi===2;
  $("#wNext").disabled=(wi===0&&!has)||(wi===1&&!nameOk);
  $("#wGo").disabled=!has||!nameOk||blocked;
  $("#wGo").textContent=mode==="auto"?"Editar automáticamente":"Crear y abrir en Asistido";
  $("#wWhy").textContent=!has?"Agrega al menos un clip para continuar.":(!nameOk?"Escribe un nombre para el video.":(st==="model"?"Resuelve el aviso del modelo para continuar.":(st==="disk"?"Libera espacio para continuar.":"")));
  $("#sumAuto").innerHTML=mode==="auto"?"<b>Qué hará el programa:</b> escuchar y transcribir, quitar silencios y muletillas, elegir un gancho, poner subtítulos palabra por palabra y ajustar el volumen. Después te muestra la <b>Revisión</b>; nada se exporta sin tu aprobación.":"<b>Modo Asistido:</b> el programa transcribe y propone los cortes, y tú decides en el editor leyendo la transcripción. La revisión final también es tuya.";
}
$("#wNext").addEventListener("click",function(){wi=Math.min(2,wi+1);wizUpdate();announce("Paso "+(wi+1)+" de 3")});
$("#wBack").addEventListener("click",function(){wi=Math.max(0,wi-1);wizUpdate()});
$("#wGo").addEventListener("click",function(){wi=0;clips=[];go(4,"normal")});

/* ---------- procesando ---------- */
var paused=false;
function renderSteps(){
  var ps=[["Preparar vista previa ligera","0:12"],["Escuchar y transcribir","1:48"],["Buscar silencios y muletillas","0:20"],["Armar subtítulos palabra por palabra","—"],["Renderizar el borrador","—"]];
  var pct=st==="fail"?[100,38,0,0,0]:(st==="gpu"?[100,100,100,100,40]:[100,100,64,0,0]);
  var box=$("#psteps");box.innerHTML="";
  ps.forEach(function(p,i){
    var v=pct[i],cls=v===100?"done":(st==="fail"&&i===1?"fail":(v>0?"run":"wait"));
    var ico=cls==="done"?"✓":(cls==="fail"?"✕":(cls==="run"?"●":"○"));
    var txt=cls==="done"?"Hecho · "+p[1]:(cls==="fail"?"Falló en 0:48":(cls==="run"?(paused?"En pausa · "+v+" %":"En curso · "+v+" %"):"En espera"));
    if(st==="gpu"&&i===4)txt=(paused?"En pausa · ":"En curso · ")+"40 % · con el procesador";
    var d=el("div","pstep "+cls,"<span class='pico' aria-hidden='true'>"+ico+"</span><div>"+p[0]+"<div class='bar' role='progressbar' aria-label='"+p[0]+"' aria-valuemin='0' aria-valuemax='100' aria-valuenow='"+v+"'><i style='width:"+v+"%'></i></div></div><span class='state mono "+(cls==="fail"?"":"muted")+"'"+(cls==="fail"?" style='color:var(--bad)'":"")+">"+txt+"</span>");
    d.setAttribute("role","listitem");box.appendChild(d)});
}
$("#pauseBtn").addEventListener("click",function(){paused=!paused;this.textContent=paused?"Reanudar":"Pausar";$("#qState").textContent=paused?"En pausa":"En curso";renderSteps();announce(paused?"Procesamiento en pausa":"Procesamiento reanudado")});
var confirmD=$("#confirm");
$("#cancelBtn").addEventListener("click",function(){confirmD.showModal()});
$("#confNo").addEventListener("click",function(){confirmD.close()});
$("#confYes").addEventListener("click",function(){confirmD.close();go(2);toast("Procesamiento cancelado. El video quedó como «Sin editar».")});

/* ---------- editor: transcripción ---------- */
var D=78;
var LINES=[{t:0,w:"Hola a todos hoy les voy a mostrar eh este este perfume",ts:[0,.7,1.4,2.2,3,3.8,4.6,5.5,9,9.6,10.1,10.8]},
 {t:12,w:"que me tiene enamorado la verdad no puedo dejar de usarlo en ningún lado"},
 {t:41.02,w:"es muy fresco línea sol dura todo el día ajá no se lo van a creer",ts:[41.02,41.18,41.4,42.1,42.38]}];
var FILL={8:1,9:1,10:1},BRAND={29:1,30:1},KEY={11:1,28:1,34:1};
var W=[],Wcut={},WEl=[];
(function(){
  var idx=0;
  LINES.forEach(function(L,li){
    var ws=L.w.split(" "),next=LINES[li+1]?LINES[li+1].t:D-2;
    var base=L.ts?L.ts[L.ts.length-1]+0.7:L.t,rest=ws.length-(L.ts?L.ts.length:0);
    var endT=li===0?12:next-1;
    ws.forEach(function(w,k){
      var t0;if(L.ts&&k<L.ts.length)t0=L.ts[k];else{var n=rest,j=k-(L.ts?L.ts.length:0);t0=base+(endT-base)*(j/Math.max(1,n))}
      W.push({w:w,t:t0,line:li,i:idx});if(FILL[idx])Wcut[idx]=true;idx++});
  });
})();
var tr=$("#tr"),lineEl=null;
(function(){
  var cl=-1;
  W.forEach(function(o){
    if(o.line!==cl){cl=o.line;lineEl=el("div","ln");var ts=el("button","ts","");ts.textContent=fmtT(LINES[cl].t);ts.setAttribute("aria-label","Ir a "+fmtT(LINES[cl].t));(function(t){ts.addEventListener("click",function(){setT(t)})})(LINES[cl].t);lineEl.appendChild(ts);tr.appendChild(lineEl)}
    var b=el("button","w"+(FILL[o.i]?" fill":"")+(BRAND[o.i]?" brand":""),"");b.textContent=o.w;b.tabIndex=-1;b.dataset.i=o.i;
    b.addEventListener("click",function(){toggleWord(o.i);setT(o.t)});
    lineEl.appendChild(b);lineEl.appendChild(document.createTextNode(" "));WEl[o.i]=b;paintWord(o.i)});
  WEl[0].tabIndex=0;
})();
function paintWord(i){var b=WEl[i],c=!!Wcut[i];b.classList.toggle("cut",c);b.setAttribute("aria-pressed",String(c));b.title=c?"Cortada: clic para recuperarla":"Clic para cortarla"}
function setWordCut(i,v){if(v)Wcut[i]=true;else delete Wcut[i];paintWord(i);setT(T)}
function toggleWord(i){var was=!!Wcut[i],w=W[i].w;act((was?"recuperar":"cortar")+" «"+w+"»",function(){setWordCut(i,!was)},function(){setWordCut(i,was)})}
tr.addEventListener("keydown",function(e){
  var b=e.target.closest(".w");if(!b)return;var i=+b.dataset.i,n=null;
  if(e.key==="ArrowRight")n=Math.min(W.length-1,i+1);else if(e.key==="ArrowLeft")n=Math.max(0,i-1);
  else if(e.key==="Home")n=0;else if(e.key==="End")n=W.length-1;
  else if(e.key==="ArrowDown"||e.key==="ArrowUp"){
    var li=W[i].line+(e.key==="ArrowDown"?1:-1);if(li<0||li>=LINES.length)return;
    var x=b.getBoundingClientRect().left,best=null,bd=1e9;
    W.forEach(function(o){if(o.line===li){var d=Math.abs(WEl[o.i].getBoundingClientRect().left-x);if(d<bd){bd=d;best=o.i}}});n=best}
  if(n!=null){e.preventDefault();WEl.forEach(function(x){x.tabIndex=-1});WEl[n].tabIndex=0;WEl[n].focus()}
});

/* ---------- deshacer / rehacer ---------- */
var U=[],R=[],undoB=$("#undo"),redoB=$("#redo"),savedT=null;
function act(label,doFn,undoFn){doFn();U.push({l:label,d:doFn,u:undoFn});R=[];updUR();dirty();announce("Hecho: "+label)}
function undo(){var a=U.pop();if(!a){announce("No hay nada que deshacer");return}a.u();R.push(a);updUR();dirty();announce("Deshecho: "+a.l)}
function redo(){var a=R.pop();if(!a){announce("No hay nada que rehacer");return}a.d();U.push(a);updUR();dirty();announce("Rehecho: "+a.l)}
function updUR(){undoB.disabled=!U.length;redoB.disabled=!R.length;undoB.title=U.length?"Deshacer: "+U[U.length-1].l+" (Ctrl+Z)":"Nada que deshacer";redoB.title=R.length?"Rehacer: "+R[R.length-1].l+" (Ctrl+Mayús+Z)":"Nada que rehacer"}
undoB.addEventListener("click",undo);redoB.addEventListener("click",redo);
function dirty(){var s=$("#saved");s.textContent="Guardando…";clearTimeout(savedT);savedT=setTimeout(function(){s.textContent="Guardado automáticamente"},800)}
updUR();

/* ---------- editor: cortes ---------- */
var cuts=[["Silencio",0.8,"0:06,2"],["Muletilla «eh»",0.4,"0:09,0"],["Muletilla «este»",0.5,"0:09,6"],["Repetición «este este»",0.9,"0:10,1"],["Silencio",0.6,"0:27,3"],["Primer intento de frase",6.1,"0:44,0"],["Silencio",2.1,"1:03,5"]];
var cOn=cuts.map(function(){return true}),cEl=[];
var cl=$("#cutList");
cuts.forEach(function(c,i){
  var li=el("li","cut-item","<div><b class='mono tm'>"+c[2]+"</b> · <span class='mono'>"+num1(c[1])+" s</span></div><button class='btn sm tg'></button><div class='why'><span class='chip'>"+c[0]+"</span><span class='st'></span><button class='btn sm ghost ls' aria-label='Escuchar antes y después del corte de "+c[2]+"'>▶ Escuchar</button></div>");
  li.tabIndex=i?-1:0;
  $(".tg",li).addEventListener("click",function(){flipCut(i)});
  $(".ls",li).addEventListener("click",function(){toast("Maqueta: aquí suena 2 s antes y 2 s después del corte, sin el corte y con el corte.")});
  cEl[i]=li;cl.appendChild(li);paintCut(i)});
function paintCut(i){
  var li=cEl[i],on=cOn[i];li.classList.toggle("rej",!on);
  $(".st",li).innerHTML=on?"<span aria-hidden='true'>✓</span> Aplicado":"<span aria-hidden='true'>✕</span> No aplicado";
  var b=$(".tg",li);b.textContent=on?"Rechazar":"Aplicar";b.setAttribute("aria-label",(on?"Rechazar":"Aplicar")+" el corte de "+cuts[i][2]);
}
function setCut(i,v){cOn[i]=v;paintCut(i);cutSum()}
function flipCut(i){var was=cOn[i];act((was?"rechazar":"aplicar")+" corte de "+cuts[i][2],function(){setCut(i,!was)},function(){setCut(i,was)})}
function cutSum(){
  var s=0,n=0;cuts.forEach(function(c,i){if(cOn[i]){s+=c[1];n++}});
  $("#cutSaved").textContent="Ahorras "+num1(s)+" s";
  $("#cutSub").textContent=n+" de "+cuts.length+" cortes aplicados · duración final "+fmtD(D-s);
  $$(".final-dur").forEach(function(e){e.textContent=fmtD(D-s)});
  $("#accAll").disabled=n===cuts.length;
}
$("#accAll").addEventListener("click",function(){
  var prev=cOn.slice();act("aplicar todos los cortes",function(){cuts.forEach(function(c,i){setCut(i,true)})},function(){prev.forEach(function(v,i){setCut(i,v)})})});
cl.addEventListener("keydown",function(e){
  var li=e.target.closest(".cut-item");if(!li)return;var i=cEl.indexOf(li),n=null;
  if(e.key==="ArrowDown")n=Math.min(cEl.length-1,i+1);else if(e.key==="ArrowUp")n=Math.max(0,i-1);
  else if((e.key==="a"||e.key==="A")&&!cOn[i]){e.preventDefault();flipCut(i);return}
  else if((e.key==="r"||e.key==="R")&&cOn[i]){e.preventDefault();flipCut(i);return}
  if(n!=null){e.preventDefault();cEl.forEach(function(x){x.tabIndex=-1});cEl[n].tabIndex=0;cEl[n].focus()}
});
cutSum();

/* ---------- editor: paneles ---------- */
var tl=tabs($(".tabs"),function(b){pviewShow(b.dataset.pv)});
function pviewShow(k){$$(".panel-view").forEach(function(p){p.classList.toggle("on",p.id==="pv-"+k)})}
function pview(k){tl.set(k)}
$("#alt").addEventListener("input",function(e){var v=e.target.value;$("#altv").textContent=v+" %";e.target.setAttribute("aria-valuetext",v+" % desde abajo");$("#subt").style.bottom=v+"%";dirty()});
var hookTxt=["Lo probé una semana y esto pasó","Nadie me creyó cuando lo huelo","Este perfume me tiene enamorado"];
var hp=$("#hooks");
hookTxt.forEach(function(t,i){var b=el("button","","");b.textContent=t+"";b.setAttribute("role","radio");b.setAttribute("aria-checked",String(i===0));b.dataset.t=t;hp.appendChild(b)});
var hooksRG=radio(hp,function(it){$("#hk").value=it.dataset.t;setHook();dirty()});
function setHook(){$("#hookt").textContent=$("#hk").value.toUpperCase();setT(T)}
$("#hk").addEventListener("input",function(){hooksRG.clear();setHook();dirty()});
$("#safeBtn").addEventListener("click",function(){var on=this.getAttribute("aria-pressed")!=="true";this.setAttribute("aria-pressed",String(on));this.textContent="Zona segura: "+(on?"visible":"oculta");$("#frame").classList.toggle("nosafe",!on)});
/* tabla de palabras (pestaña Subtítulos) */
var wt=[["es","0:41,02","0:41,18"],["muy","0:41,18","0:41,40"],["fresco","0:41,40","0:41,95"],["línea sol","0:42,10","0:42,62",1]];
var wtb=$("#wordTb");
wt.forEach(function(r){
  var tr2=el("tr","wordrow","<td style='font-family:var(--font)'><button aria-pressed='false' aria-label='Elegir la palabra «"+r[0]+"»'>"+(r[3]?"<span class='w brand'>"+r[0]+"</span>":r[0])+"</button></td><td class='n'>"+r[1]+"</td><td class='n'>"+r[2]+"</td>");
  $("button",tr2).addEventListener("click",function(){
    $$(".wordrow button").forEach(function(x){x.setAttribute("aria-pressed","false");x.closest("tr").classList.remove("sel")});
    this.setAttribute("aria-pressed","true");$$("[data-w]").forEach(function(x){x.disabled=false});$("#wordHint").textContent="Elegida: «"+r[0]+"». Unir, separar o corregir cambia solo esta palabra.";announce("Palabra elegida: "+r[0])});
  wtb.appendChild(tr2)});
$$("[data-w]").forEach(function(b){b.addEventListener("click",function(){toast("Maqueta: aquí se "+b.textContent.toLowerCase()+" la palabra elegida; los tiempos no cambian.")})});

/* ---------- editor: línea de tiempo, reproducción y marcas ---------- */
var T=1.4,playing=false,rate=1,tm=null,mIn=null,mOut=null,selClip=null;
function pc(t){return (t/D*100)+"%"}
var rl=$("#ruler");for(var s=0;s<=D;s+=10){var sp=el("span","",fmtT(s));sp.style.left=pc(s);if(s===0)sp.style.transform="none";rl.appendChild(sp)}
var lanesIdx={lv:[],ls:[],lt:[],la:[]},LANE=["lv","ls","lt","la"];
var LBL={v:"Video",x:"Corte",s:"Subtítulos",t:"Texto",a:"Sonido"};
function clip(l,cls,a,b,t,sel){
  var c=el("button","clip "+cls,"");c.textContent=t;c.style.left=pc(a);c.style.width=pc(b-a);
  var lab=LBL[cls]+(t&&cls!=="x"&&cls!=="s"?" «"+t+"»":"")+", de "+fmtT(a)+" a "+fmtT(b);
  c.setAttribute("aria-label",lab);c.setAttribute("aria-pressed",String(!!sel));c.tabIndex=-1;c.dataset.a=a;c.dataset.b=b;c.dataset.lab=lab;
  c.addEventListener("click",function(){selectClip(c)});
  $("#"+l).appendChild(c);lanesIdx[l].push(c);if(sel)selClip=c;return c}
clip("lv","v",0,6.2,"Clip 1");clip("lv","x",6.2,7,"✂");clip("lv","v",7,9,"");clip("lv","x",9,11,"✂");clip("lv","v",11,27.3,"Clip 2");clip("lv","x",27.3,27.9,"✂");clip("lv","v",27.9,44,"Clip 3");clip("lv","x",44,50,"✂ repetición");clip("lv","v",50,63.5,"Clip 4");clip("lv","x",63.5,65.6,"✂");clip("lv","v",65.6,78,"Clip 5");
for(var k=0;k<78;k+=6){clip("ls","s",k,Math.min(k+5.4,78),"palabras")}
clip("lt","t",0,3.2,"Gancho",true);clip("lt","t",30,36,"Texto");
clip("la","a",0,2,"whoosh");clip("la","a",41,43,"ding");
LANE.forEach(function(l){var f=lanesIdx[l][0];f.tabIndex=0});
function selectClip(c){
  $$(".clip").forEach(function(x){x.setAttribute("aria-pressed","false")});c.setAttribute("aria-pressed","true");selClip=c;
  var cls=c.className.replace("clip ","");
  $("#selChip").textContent="Seleccionado: "+(cls==="t"?(c.textContent==="Gancho"?"gancho":"texto"):LBL[cls].toLowerCase())+" "+fmtT(+c.dataset.a)+"–"+fmtT(+c.dataset.b);
}
LANE.forEach(function(l,li){
  $("#"+l).addEventListener("keydown",function(e){
    var c=e.target.closest(".clip");if(!c)return;var arr=lanesIdx[l],i=arr.indexOf(c),n=null;
    if(e.key==="ArrowRight")n=arr[Math.min(arr.length-1,i+1)];else if(e.key==="ArrowLeft")n=arr[Math.max(0,i-1)];
    else if(e.key==="Home")n=arr[0];else if(e.key==="End")n=arr[arr.length-1];
    else if(e.key==="ArrowDown"||e.key==="ArrowUp"){
      var tj=LANE[li+(e.key==="ArrowDown"?1:-1)];if(!tj)return;var a=+c.dataset.a,best=lanesIdx[tj][0],bd=1e9;
      lanesIdx[tj].forEach(function(o){var d=Math.abs(+o.dataset.a-a);if(d<bd){bd=d;best=o}});n=best}
    if(n){e.preventDefault();LANE.forEach(function(x){lanesIdx[x].forEach(function(o){o.tabIndex=-1})});n.tabIndex=0;n.focus()}
  })});
var lanesEl=$("#lanes"),dragging=false;
function seekX(x){var r=lanesEl.getBoundingClientRect();setT(Math.max(0,Math.min(D,(x-r.left)/r.width*D)))}
lanesEl.addEventListener("pointerdown",function(e){
  if(e.button!==0)return;seekX(e.clientX);
  if(!e.target.closest(".clip")){dragging=true;try{lanesEl.setPointerCapture(e.pointerId)}catch(x){}rl.focus({preventScroll:true})}});
lanesEl.addEventListener("pointermove",function(e){if(dragging)seekX(e.clientX)});
lanesEl.addEventListener("pointerup",function(){dragging=false});
rl.addEventListener("keydown",function(e){
  var d=0;if(e.key==="ArrowRight")d=e.shiftKey?5:1;else if(e.key==="ArrowLeft")d=e.shiftKey?-5:-1;else if(e.key==="PageUp")d=10;else if(e.key==="PageDown")d=-10;
  if(d){e.preventDefault();setT(T+d)}else if(e.key==="Home"){e.preventDefault();setT(0)}else if(e.key==="End"){e.preventDefault();setT(D)}});

var cuesNow=-1;
function wordAt(t){var k=0;for(var i=0;i<W.length;i++){if(W[i].t<=t+1e-6)k=i;else break}return k}
function setT(x){
  T=Math.max(0,Math.min(D,x));
  $("#ph").style.left=pc(T);
  $("#timeTxt").textContent=fmtT(T)+" / "+fmtT(D);
  rl.setAttribute("aria-valuenow",Math.round(T));rl.setAttribute("aria-valuetext",fmtT(T));
  var k=wordAt(T),L=W[k].line,start=k;while(start>0&&W[start-1].line===L&&(k-start)<2)start--;
  var sub=$("#subt"),html=[];
  if(!Wcut[k]&&T>=W[0].t){for(var j=start;j<=k;j++){if(Wcut[j])continue;html.push(KEY[j]?"<em>"+esc(W[j].w)+"</em>":"<span>"+esc(W[j].w)+"</span>")}}
  sub.innerHTML=html.join(" ");
  $("#hookt").hidden=!(T<3.2&&$("#hk").value.trim());
  if(cuesNow!==k){if(WEl[cuesNow])WEl[cuesNow].classList.remove("now");WEl[k].classList.add("now");cuesNow=k}
}
function ui(){
  var p=$("#play");p.textContent=playing?"❚❚":"▶";p.setAttribute("aria-label",playing?"Pausar (Espacio)":"Reproducir (Espacio)");
  var c=$("#rateChip");c.hidden=!(playing&&rate!==1);c.textContent=(rate<0?"◀ ×"+(-rate):"×"+rate);
}
function tick(){setT(T+rate*(RM?1:.1));if((rate>0&&T>=D)||(rate<0&&T<=0))stopP()}
function startP(){clearInterval(tm);playing=true;tm=setInterval(tick,RM?1000:100);ui()}
function stopP(){clearInterval(tm);playing=false;rate=1;ui()}
$("#play").addEventListener("click",function(){if(playing)stopP();else{rate=1;startP()}});
function jkl(dir){if(!playing||(rate>0)!==(dir>0))rate=dir;else rate=Math.max(-4,Math.min(4,rate*2));if(Math.abs(rate)>4)rate=dir*4;startP();announce(dir>0?"Adelante ×"+Math.abs(rate):"Atrás ×"+Math.abs(rate))}
$("#fwd").addEventListener("click",function(){jkl(1)});$("#rev").addEventListener("click",function(){jkl(-1)});
function markIO(){
  $("#ioChip").textContent="Entrada "+(mIn==null?"—":fmtD(mIn))+" · Salida "+(mOut==null?"—":fmtD(mOut));
  var a=$("#markIn"),b=$("#markOut");a.hidden=mIn==null;b.hidden=mOut==null;if(mIn!=null)a.style.left=pc(mIn);if(mOut!=null)b.style.left=pc(mOut)}
function save(){var s=$("#saved");s.textContent="Guardado ahora";clearTimeout(savedT);announce("Proyecto guardado")}

/* ---------- atajos globales ---------- */
var keysD=$("#keys");
$("#keysBtn").addEventListener("click",function(){keysD.showModal()});
$("#keysClose").addEventListener("click",function(){keysD.close()});
function typing(t){return t&&((t.tagName==="INPUT"&&!/^(checkbox|radio|range|button)$/.test(t.type))||t.tagName==="TEXTAREA"||t.tagName==="SELECT"||t.isContentEditable)}
document.addEventListener("keydown",function(e){
  if(keysD.open||confirmD.open||typing(e.target))return;
  if(e.key==="?"){e.preventDefault();keysD.showModal();return}
  if(!$("#s5").classList.contains("on"))return;
  var mod=e.ctrlKey||e.metaKey,k=e.key.toLowerCase();
  if(mod&&k==="z"){e.preventDefault();if(e.shiftKey)redo();else undo();return}
  if(mod&&k==="y"){e.preventDefault();redo();return}
  if(mod&&k==="s"){e.preventDefault();save();return}
  if(mod||e.altKey)return;
  if(k==="j"){jkl(-1)}else if(k==="k"){stopP()}else if(k==="l"){jkl(1)}
  else if(k==="i"){if(mOut!=null&&T>=mOut)mOut=null;mIn=T;markIO();announce("Entrada marcada en "+fmtT(T))}
  else if(k==="o"){if(mIn!=null&&T<=mIn){toast("La salida debe estar después de la entrada.");return}mOut=T;markIO();announce("Salida marcada en "+fmtT(T))}
  else if(e.key===" "&&!e.target.closest("button,a,select,input,summary,[role=tab],[role=radio]")){e.preventDefault();if(playing)stopP();else{rate=1;startP()}}
});

/* ---------- revisión ---------- */
function renderSheet(){
  var sh=$("#sheet");sh.innerHTML="";
  for(var q=0;q<18;q++){
    var flag=q===13,bad=flag&&st==="block";
    var f=el("button","f"+(flag?" flag":"")+(bad?" bad":""),"<i></i><small>"+fmtT(q*3)+"</small>"+(flag?"<span class='lt "+(bad?"bad":"warn")+" badge' aria-hidden='true'>"+(bad?"✕":"!")+"</span>":""));
    f.setAttribute("aria-label","Cuadro de "+fmtT(q*3)+(flag?(bad?", con error":", con advertencia"):""));
    f.style.setProperty("--g1","hsl("+(210+(q%5)*14)+",22%,32%)");f.style.setProperty("--g2","hsl("+(215+(q%4)*10)+",25%,12%)");
    if(flag){f.dataset.go=5;f.addEventListener("click",function(){setT(39)})}else f.addEventListener("click",function(){toast("Maqueta: aquí se amplía el cuadro y se oye ese momento.")});
    sh.appendChild(f)}
}

/* ---------- exportar ---------- */
radio($$(".seg[aria-labelledby=perfL]")[0]);radio($$(".seg[aria-labelledby=fpsL]")[0]);
var expT=null;
function resetExport(){clearInterval(expT);$("#expRun").hidden=true;$("#expDone").hidden=true;$("#expGo").textContent="Exportar ahora";$("#expGo").disabled=st==="disk"}
$("#expGo").addEventListener("click",function(){
  var b=this,v=0;b.disabled=true;b.textContent="Exportando…";$("#expRun").hidden=false;$("#expDone").hidden=true;
  clearInterval(expT);expT=setInterval(function(){
    v=Math.min(100,v+10);$("#expPct").textContent=v+" %";$("#expBar").setAttribute("aria-valuenow",v);$("#expBar i").style.width=v+"%";
    if(v>=100){clearInterval(expT);$("#expRun").hidden=true;$("#expDone").hidden=false;b.disabled=false;b.textContent="Exportar otra vez";announce("Exportación terminada (simulación)")}
  },RM?200:350);
});

/* ---------- rendimiento CPU / GPU (contenido de la Fase 0, sin cambios) ---------- */
var perfMode="auto",PN={auto:"Automático",split:"Repartir CPU + GPU",gpu:"Priorizar GPU",cpu:"Solo CPU"};
var tasks=[
  ["Transcribir (Whisper)",{auto:"gpu",split:"gpu",gpu:"gpu",cpu:"cpu"},"CPU ≈ 0,75× la duración · GPU ≈ 0,1× la duración (medido)"],
  ["Detectar silencios y cortes",{auto:"cpu",split:"cpu",gpu:"cpu",cpu:"cpu"},"< 1 s"],
  ["Vista previa liviana",{auto:"cpu",split:"cpu",gpu:"gpu",cpu:"cpu"},"≈ 2,5 s por minuto"],
  ["Luz, color y ruido",{auto:"cpu",split:"cpu",gpu:"gpu",cpu:"cpu"},"⚠ falta medir"],
  ["Exportar (codificar)",{auto:"gpu",split:"both",gpu:"gpu",cpu:"cpu"},"≈ 20 s por minuto"],
  ["Calidad máxima (IA)",{auto:"gpu",split:"gpu",gpu:"gpu",cpu:"cpu"},"⚠ falta medir · opcional"]
];
var names={gpu:"GPU",cpu:"CPU",both:"CPU+GPU"};
function renderPerf(){
  var tb=$("#perfRows");tb.innerHTML="";
  tasks.forEach(function(t){
    var d=t[1][perfMode],note=t[2];
    if(st==="gpu"&&t[0].indexOf("Exportar")===0&&d!=="cpu"){d="cpu";note+=" · respaldo: la GPU falló"}
    tb.insertAdjacentHTML("beforeend","<tr><td>"+t[0]+"</td><td><span class='dev "+d+"'>"+names[d]+"</span></td><td class='muted'>"+note+"</td></tr>")});
  $("#perfMode").textContent=PN[perfMode];
  var g=$("#useGpu");g.disabled=perfMode==="cpu";if(perfMode==="cpu")g.checked=false;
}
radio($(".perf .seg"),function(it){perfMode=it.dataset.perf;renderPerf()});

/* ---------- arranque ---------- */
function fit(){var f=$("#frame");if(f)f.style.setProperty("--fh",f.clientHeight+"px")}
addEventListener("resize",fit);if(window.ResizeObserver)new ResizeObserver(fit).observe($("#frame"));
$$("main h1").forEach(function(h){h.setAttribute("tabindex","-1")});
setWs("agency");
if(/ws=fcb/.test(location.search))setWs("fcb");
setT(1.4);markIO();renderSheet();wizUpdate();
var m=(location.hash||"").match(/^#s(\d+)(?::(\w+))?/);
go(m?m[1]:1,m?(m[2]||"normal"):"normal");
})();
