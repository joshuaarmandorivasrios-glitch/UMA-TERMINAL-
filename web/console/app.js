const $=s=>document.querySelector(s), main=$("#main");
const state={view:"home",projects:[],projectId:null,terminals:[],terminalId:null,cursor:0,poll:null,dir:".",file:null};
const esc=s=>String(s??"");
function node(tag,cls,txt){const n=document.createElement(tag);if(cls)n.className=cls;if(txt!==undefined)n.textContent=txt;return n}
function button(label,fn,cls="btn"){const b=node("button",cls,label);b.type="button";b.addEventListener("click",fn);return b}
function toast(message,error=false){const t=$("#toast");t.textContent=message;t.className="toast"+(error?" error":"");t.hidden=false;clearTimeout(toast.timer);toast.timer=setTimeout(()=>t.hidden=true,3500)}
async function api(path,opts={}){const r=await fetch(path,{cache:"no-store",...opts,headers:{"Content-Type":"application/json",...(opts.headers||{})}});let d={};try{d=await r.json()}catch{}if(!r.ok)throw Error(d.error||("HTTP "+r.status));return d}
const post=(path,data)=>api(path,{method:"POST",body:JSON.stringify(data)});
function head(title,sub,actions=[]){const h=node("div","page-head"),l=node("div");l.append(node("div","eyebrow","UMA · LOCAL"),node("h1","",title),node("p","",sub||""));const a=node("div","toolbar");actions.forEach(x=>a.append(x));h.append(l,a);return h}
function card(title,body){const c=node("section","card");c.append(node("h2","",title));c.append(body);return c}
function empty(msg){return node("div","empty",msg)}
function item(label,value){const r=node("div","item");r.append(node("span","",label),node("span","tag",value));return r}
function setView(v){state.view=v;document.querySelectorAll(".nav").forEach(b=>b.classList.toggle("active",b.dataset.view===v));render()}
document.querySelectorAll(".nav").forEach(b=>b.addEventListener("click",()=>setView(b.dataset.view)));
$("#refreshBtn").addEventListener("click",()=>refresh().then(render).catch(e=>toast(e.message,true)));
async function refresh(){const tasks=[["status","/api/status"],["queue","/api/queue"],["jobs","/api/jobs?limit=20"],["projects","/api/projects"],["agents","/api/agents"],["diagnostics","/api/diagnostics?limit=12"],["sessions","/api/terminal/sessions"]];const out=await Promise.all(tasks.map(async([k,u])=>{try{return[k,await api(u)]}catch(e){return[k,{error:e.message}]}}));state.data=Object.fromEntries(out);state.projects=state.data.projects?.projects||[];if(!state.projectId)state.projectId=state.data.projects?.active_id||state.projects[0]?.id||null;if(!state.terminalId)state.terminalId=state.data.sessions?.sessions?.find(s=>s.status==="running")?.id||null;const connected=state.data.status?.connected===true;$("#apiDot").className="dot "+(connected?"good":state.data.status?.error?"bad":"");$("#apiLabel").textContent=connected?"Agent Bridge conectado":"Consola local · Bridge desconectado"}
function render(){if(!state.data){main.replaceChildren(node("div","empty","Cargando UMA…"));return}({home:home,terminal:terminal,projects:projects,jobs:jobs,git:git,diagnostics:diagnostics}[state.view]||home)();startPoll()}
function home(){const d=state.data,q=d.queue?.counts||{},grid=node("div","grid");grid.append(card("Terminal local",node("div","metric",String(d.sessions?.sessions?.filter(s=>s.status==="running").length||0))),card("Trabajos activos",node("div","metric",String(d.queue?.active??"—"))),card("Proyectos",node("div","metric",String(state.projects.length))),card("Diagnósticos",node("div","metric",String(d.diagnostics?.reports?.length??d.diagnostics?.items?.length??0))));const left=node("div","stack"),right=node("div","stack"),health=node("div","list");health.append(item("API de consola","activa"),item("Agent Bridge",d.status?.connected?"conectado":"desconectado"),item("Cola local",d.queue?.error?"sin respuesta":"disponible"),item("Terminal PTY","local"));left.append(card("Estado del entorno",health));const counts=node("div","list");["queued","running","approval_required","completed","failed","cancelled"].forEach(k=>counts.append(item(k.replaceAll("_"," "),String(q[k]||0))));right.append(card("Cola de trabajos",counts));const split=node("div","split");split.append(left,right);main.replaceChildren(head("Resumen","Vista operativa del núcleo local de UMA.",[button("Actualizar",()=>refresh().then(render))]),grid,split)}
function terminal(){
 const wrap=node("div","stack"),sessions=state.data.sessions?.sessions||[],active=sessions.filter(s=>s.status==="running"),history=sessions.filter(s=>s.status!=="running"),tabs=node("div","session-tabs");
 active.forEach(s=>{const b=button(s.title+" · activa",()=>{state.terminalId=s.id;state.cursor=0;render();startPoll()},"btn"+(s.id===state.terminalId?" active-session":""));tabs.append(b)});
 const create=button("＋ Nueva terminal",async()=>{try{const s=await post("/api/terminal/sessions",{rows:28,cols:90,title:"Terminal UMA",project_id:state.projectId});state.terminalId=s.id;state.cursor=0;await refresh();render();startPoll()}catch(e){toast(e.message,true)}},"btn primary");
 const out=node("pre","term-output");out.id="termOutput";out.textContent=state.terminalId?"Conectando con la sesión…":"Selecciona o crea una terminal activa.";
 const top=node("div","term-head");top.append(node("strong","","PTY local"),node("span","muted small","Los comandos usan los permisos de tu usuario"));
 const panel=node("div","terminal");panel.append(top,out);
 const input=node("div","term-input"),area=node("textarea");area.rows=2;area.placeholder="Escribe un comando o entrada interactiva…";
 const send=button("Enviar",async()=>{if(!state.terminalId)return toast("Crea una terminal primero",true);if(!area.value)return;try{await post("/api/terminal/input",{id:state.terminalId,data:area.value.endsWith("\n")?area.value:area.value+"\n"});area.value=""}catch(e){toast(e.message,true)}},"btn primary");
 area.addEventListener("keydown",e=>{if(e.key==="Enter"&&(e.ctrlKey||e.metaKey)){e.preventDefault();send.click()}});
 input.append(area,send);panel.append(input);
 const stop=button("Detener",async()=>{const id=state.terminalId;if(!id)return;try{await post("/api/terminal/stop",{id});await refresh();render();toast("Proceso detenido; la sesión aún puede cerrarse o eliminarse")}catch(e){toast(e.message,true)}});
 const close=button("Cerrar sesión",async()=>{const id=state.terminalId;if(!id)return;close.disabled=true;clearInterval(state.poll);state.poll=null;try{const result=await post("/api/terminal/close",{id});if(result.status!=="closed")throw Error("UMA no confirmó el cierre de la sesión");state.terminalId=null;state.cursor=0;await refresh();render();toast("Terminal cerrada")}catch(e){toast(e.message,true);close.disabled=false;startPoll()}});
 const remove=button("Eliminar registro",async()=>{const id=state.terminalId;if(!id)return;try{await post("/api/terminal/delete",{id});state.terminalId=null;state.cursor=0;await refresh();render();toast("Registro de terminal eliminado")}catch(e){toast(e.message,true)}});
 const controls=node("div","toolbar");controls.append(button("Ctrl+C",()=>state.terminalId&&post("/api/terminal/input",{id:state.terminalId,data:"\u0003"}).catch(e=>toast(e.message,true))),stop,close,remove);
 wrap.append(tabs,create,panel,controls,node("p","muted small","Entrada: Ctrl+Enter para enviar. En el teléfono también puedes usar el botón Enviar. La compatibilidad TUI/ANSI todavía es limitada."));
 if(history.length){const rows=node("div","list");history.forEach(s=>{const row=node("div","item"),info=node("div");info.append(node("strong","",s.title||"Terminal"),node("div","muted small",(s.status||"cerrada")+" · "+s.id));const del=button("Eliminar",async()=>{try{await post("/api/terminal/delete",{id:s.id});if(state.terminalId===s.id)state.terminalId=null;await refresh();render();toast("Registro eliminado")}catch(e){toast(e.message,true)}},"btn danger");row.append(info,del);rows.append(row)});wrap.append(card("Historial de terminales",rows))}
 main.replaceChildren(head("Terminal","Sesiones PTY reales en el dispositivo; las cerradas salen de las sesiones activas."),wrap);
 if(state.terminalId)readTerminal()
}
async function readTerminal(){try{const r=await api("/api/terminal/read?id="+encodeURIComponent(state.terminalId)+"&after="+state.cursor);const raw=atob(r.data||"");const bytes=Uint8Array.from(raw,c=>c.charCodeAt(0));const text=new TextDecoder().decode(bytes).replace(/\x1B\[[0-?]*[ -/]*[@-~]/g,"");const out=$("#termOutput");if(out){if(r.truncated)out.textContent+="\n[Salida anterior recortada]\n";out.textContent+=text;out.scrollTop=out.scrollHeight}state.cursor=r.offset}catch(e){if(!String(e.message).includes("404"))toast(e.message,true)}}
function startPoll(){clearInterval(state.poll);if(state.view==="terminal"&&state.terminalId)state.poll=setInterval(readTerminal,700)}
function projects(){
 const box=node("div","split"),list=node("div","stack"),files=node("div","stack"),sel=node("select");
 state.projects.forEach(p=>{const o=node("option","",p.name);o.value=p.id;o.selected=p.id===state.projectId;sel.append(o)});
 sel.addEventListener("change",async()=>{try{state.projectId=sel.value;await post("/api/projects/active",{project_id:state.projectId});state.dir=".";state.file=null;render()}catch(e){toast(e.message,true)}});
 list.append(card("Proyecto activo",sel));
 list.append(node("p","muted small","Los proyectos se registran desde el CLI local. La consola solo accede a las raíces autorizadas."));
 const fileBox=node("div","card");fileBox.append(node("h2","","Explorador de archivos"));
 const search=node("input","");search.type="search";search.id="workspaceSearch";search.placeholder="Filtrar nombres o buscar contenido…";search.setAttribute("aria-label","Buscar nombres o contenido de archivos");
 const crumb=node("div","crumb",state.dir),entries=node("div","list");entries.id="entries";
 const tools=node("div","toolbar");const newName=node("input","");newName.id="workspaceNewName";newName.placeholder="Nombre del nuevo elemento";newName.setAttribute("aria-label","Nombre del nuevo archivo o carpeta");tools.append(button("Actualizar",()=>loadFiles()),search,button("Buscar contenido",searchWorkspace),newName,button("Solicitar archivo",()=>createWorkspace("file")),button("Solicitar carpeta",()=>createWorkspace("directory")));
 fileBox.append(tools,crumb,entries);files.append(fileBox);box.append(list,files);
 main.replaceChildren(head("Workspace","Explora y edita archivos de proyectos registrados. Las escrituras requieren aprobación local."),box);
 search.addEventListener("input",()=>{const term=search.value.trim().toLocaleLowerCase();entries.querySelectorAll("[data-file-name]").forEach(row=>{row.hidden=!row.dataset.fileName.toLocaleLowerCase().includes(term)})});
 loadFiles();
}
async function searchWorkspace(){
 const term=$("#workspaceSearch")?.value.trim();if(!term)return toast("Escribe qué texto quieres buscar",true);
 const host=$("#entries");if(!host)return;
 host.replaceChildren(node("div","muted","Buscando en archivos permitidos…"));
 try{
  const q=new URLSearchParams({project_id:state.projectId||"",path:state.dir,q:term}),d=await api("/api/workspace/search?"+q);
  host.replaceChildren();
  (d.results||[]).forEach(hit=>{
   const row=node("div","file");row.append(node("span","","⌕"),node("span","file-name",hit.path+":"+hit.line),node("span","muted small",hit.preview));
   row.addEventListener("click",()=>openWorkspaceEditor(hit.path));host.append(row)
  });
  if(!d.results?.length)host.append(empty("No se encontraron coincidencias."));
  host.append(node("p","muted small","Archivos revisados: "+d.scanned_files+" · Datos leídos: "+d.scanned_bytes+" bytes"+(d.truncated?" · Búsqueda limitada; refina el texto o la carpeta.":"")));
 }catch(e){host.replaceChildren(empty(e.message))}
}
async function createWorkspace(kind){
 const field=$("#workspaceNewName"),name=field?.value.trim();
 if(!name)return toast("Escribe el nombre del archivo o carpeta",true);
 try{
  const result=await post("/api/workspace/create",{project_id:state.projectId,parent:state.dir,name,kind,text:""});
  toast("Solicitud "+result.job_id+" creada. Falta aprobación local desde Termux.");
  field.value="";
 }catch(e){toast(e.message,true)}
}
async function openWorkspaceEditor(path){
 const host=$("#entries");if(!host)return;
 try{
  const f=await api("/api/workspace/read?"+new URLSearchParams({path,project_id:state.projectId||""}));
  const panel=node("section","card"),title=node("h2","",f.path),meta=node("p","muted small","UTF-8 · "+f.size+" bytes · SHA-256 "+f.sha256.slice(0,16)+"…");
  const editor=node("textarea","");editor.value=f.content;editor.rows=18;editor.setAttribute("aria-label","Contenido del archivo "+f.path);
  editor.style.width="100%";editor.style.boxSizing="border-box";editor.style.fontFamily="ui-monospace,monospace";
  const preview=node("div","stack"),status=node("p","muted small","Los cambios todavía no se han enviado.");
  const actions=node("div","toolbar"),previewBtn=button("Comparar cambios",()=>{
   const before=f.content.split("\n"),after=editor.value.split("\n");
   preview.replaceChildren();
   if(before.length>1200||after.length>1200){
    preview.append(node("p","muted small","El archivo supera el límite de comparación detallada (1.200 líneas). Revisa el original y la propuesta por separado."));
    const columns=node("div","split"),old=node("pre","code"),next=node("pre","code");
    old.textContent=f.content;next.textContent=editor.value;columns.append(card("Original",old),card("Propuesta",next));preview.append(columns);return;
   }
   const n=before.length,m=after.length,width=m+1,dp=new Uint16Array((n+1)*width);
   for(let i=n-1;i>=0;i--)for(let j=m-1;j>=0;j--)dp[i*width+j]=before[i]===after[j]?dp[(i+1)*width+j+1]+1:Math.max(dp[(i+1)*width+j],dp[i*width+j+1]);
   const diff=[];let i=0,j=0,added=0,removed=0;
   while(i<n||j<m){
    if(i<n&&j<m&&before[i]===after[j]){diff.push("  "+before[i]);i++;j++}
    else if(j<m&&(i===n||dp[i*width+j+1]>=dp[(i+1)*width+j])){diff.push("+ "+after[j]);added++;j++}
    else{diff.push("- "+before[i]);removed++;i++}
   }
   const summary=node("p","muted small","+"+added+" líneas añadidas · −"+removed+" líneas eliminadas · comparación LCS");
   const output=node("pre","code");output.textContent=diff.join("\n");output.style.whiteSpace="pre-wrap";output.style.maxHeight="420px";output.style.overflow="auto";
   preview.append(summary,output);
  });
  const save=button("Solicitar guardado",async()=>{
   if(editor.value===f.content){toast("No hay cambios que guardar");return}
   save.disabled=true;status.textContent="Enviando solicitud al motor local…";
   try{
    const result=await post("/api/workspace/write",{project_id:state.projectId,path:f.path,text:editor.value,expected_sha256:f.sha256});
    status.textContent="Solicitud "+result.job_id+" creada. Estado: "+result.status+". La escritura NO está aplicada todavía; debes aprobarla desde Termux.";
    toast("Solicitud creada; falta aprobación local");
   }catch(e){status.textContent=e.message;toast(e.message,true);save.disabled=false}
  },"btn primary");
  actions.append(previewBtn,save,button("Cerrar editor",()=>panel.remove()));
  panel.append(title,meta,editor,actions,status,preview);host.prepend(panel);
 }catch(e){toast(e.message,true)}
}
async function loadFiles(){
 const host=$("#entries");if(!host)return;host.replaceChildren(node("div","muted","Cargando…"));
 try{
  const q=new URLSearchParams({path:state.dir,project_id:state.projectId||""}),d=await api("/api/workspace/list?"+q);host.replaceChildren();
  if(state.dir!=="."){const up=node("div","file");up.append(node("span","","↰"),node("span","file-name","Subir nivel"));up.addEventListener("click",()=>{state.dir=state.dir.split("/").slice(0,-1).join("/")||".";projects()});host.append(up)}
  (d.entries||[]).forEach(e=>{
   const row=node("div","file");row.dataset.fileName=e.name;row.append(node("span","",e.type==="directory"?"▸":"▤"),node("span","file-name",e.name),node("span","muted small",e.type==="file"?String(e.size??"")+" B":""));
   row.addEventListener("click",()=>{const path=(state.dir==="."?"":state.dir+"/")+e.name;if(e.type==="directory"){state.dir=path;projects()}else if(e.readable){openWorkspaceEditor(path)}else{toast("Archivo no disponible para edición: binario, protegido o demasiado grande",true)}});
   host.append(row)
  });
  if(!d.entries?.length)host.append(empty("Carpeta vacía o sin archivos visibles."));
 }catch(e){host.replaceChildren(empty(e.message))}
}
async function jobs(){const d=state.data.jobs?.jobs||[],box=node("div","list");if(!d.length)box.append(empty(state.data.jobs?.error||"Todavía no hay trabajos."));d.forEach(j=>{const r=node("div","item"),l=node("div");l.append(node("strong","",j.title),node("div","muted small",j.id+" · "+j.completed_count+"/"+j.step_count+" pasos"));r.append(l,node("span","tag "+(j.status==="failed"?"bad":j.status==="completed"?"good":""),j.status));if(["queued","running","approval_required"].includes(j.status))r.append(button("Cancelar",()=>post("/api/jobs/"+j.id+"/cancel",{}).then(refresh).then(render).catch(e=>toast(e.message,true)),"btn danger"));box.append(r)});const agents=node("div","list");(state.data.agents?.agents||[]).forEach(a=>agents.append(item(a.name,a.status|| (a.available?"disponible":"no configurado"))));main.replaceChildren(head("Agentes y trabajos","Supervisión y cancelación local. Las aprobaciones sensibles siguen en el CLI del operador."),card("Trabajos recientes",box),card("Agentes registrados",agents))}
async function git(){const box=node("div","stack"),toolbar=node("div","toolbar"),sel=node("select");state.projects.forEach(p=>{const o=node("option","",p.name);o.value=p.id;o.selected=p.id===state.projectId;sel.append(o)});sel.addEventListener("change",()=>{state.projectId=sel.value;git()});toolbar.append(sel,button("Estado",()=>gitPanel("status")),button("Ramas",()=>gitPanel("branches")),button("Historial",()=>gitPanel("history")));const result=node("pre","code");result.textContent="Elige una vista de Git.";box.append(toolbar,result);main.replaceChildren(head("Git","Consultas de solo lectura. No se hacen commits, pulls ni pushes desde esta consola."),box);gitPanel("status")}
async function gitPanel(kind){const out=$("pre.code");if(!out)return;try{const d=await api("/api/git/"+kind+"?"+new URLSearchParams({project_id:state.projectId||""}));out.textContent=JSON.stringify(d,null,2)}catch(e){out.textContent=e.message}}
function diagnostics(){const reports=state.data.diagnostics?.reports||state.data.diagnostics?.items||[],list=node("div","list");if(!reports.length)list.append(empty(state.data.diagnostics?.error||"No hay diagnósticos guardados."));reports.forEach(d=>{const c=node("div","item"),l=node("div");l.append(node("strong","",d.kind||d.source||"Reporte"),node("div","muted small",d.id||""),node("div","small",d.message||""));c.append(l,node("span","tag",d.route||"local"));list.append(c)});main.replaceChildren(head("Diagnóstico","Reportes locales; no se envían automáticamente a Internet."),card("Últimos reportes",list))}
async function boot(){try{await refresh();render();startPoll()}catch(e){main.replaceChildren(node("div","empty","No se pudo iniciar la consola: "+e.message))}}
boot();
