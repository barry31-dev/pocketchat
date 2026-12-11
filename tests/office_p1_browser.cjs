/* Cross-client acceptance against an owned loopback fixture, never a real account. */
const {spawn, execFileSync} = require('node:child_process');
const fs = require('node:fs/promises');
const path = require('node:path');
const assert = require('node:assert/strict');
const {once} = require('node:events');
const root = path.resolve(__dirname, '..');
const python = process.env.OFFICE_PYTHON || 'python3';
const output = process.env.OFFICE_OUTPUT;
// Fast state-machine regressions: real app handlers, controlled asynchronous I/O.
// No browser, provider, Python process, filesystem fixtures or evidence files.
async function raceAcceptance() {
 const vm = require('node:vm');
 const {createHash, webcrypto} = require('node:crypto');
 const appPath = path.join(root, 'pocketchat/office_static/app.js');
 // Optional stdin source supports private historical snapshots without changing the worktree.
 const source = process.env.OFFICE_RACE_SOURCE_STDIN === '1'
  ? require('node:fs').readFileSync(0, 'utf8') : await fs.readFile(appPath, 'utf8');
 const startup = source.indexOf('(async()=>{try{const token=location.hash');
 assert.ok(startup > 0, 'Find the app startup boundary; never execute its network bootstrap implicitly.');
 console.log(JSON.stringify({mode: 'office-node-vm-races', node: process.version,
  app_sha256: createHash('sha256').update(source).digest('hex')}));
 const A = 'a'.repeat(32), B = 'b'.repeat(32), C = 'c'.repeat(32), SID = 'd'.repeat(32), RID = 'e'.repeat(32);
 const workspace = 'fixture-workspace';
 const legacyKey = 'pocketchat.pending-request.v1';
 const pendingKey = 'pocketchat.pending-request.v2:' + workspace;
 const clone = value => JSON.parse(JSON.stringify(value));
 const conversation = id => ({id, title: id, archived: false, sources: [], messages: [], artifacts: [], runs: []});
 const deferred = () => {let resolve; const promise = new Promise(r => {resolve = r;}); return {promise, resolve};};
 const settle = async () => {for (let i = 0; i < 20; i++) await Promise.resolve();};
 class Element {
  constructor(tag = 'div') {
   this.tagName = tag; this.children = []; this.value = ''; this.checked = false;
   this.disabled = false; this.hidden = false; this.dataset = {}; this.className = '';
   this.files = []; this.attributes = {}; this.parent = null; this._text = ''; this.style={};this.scrollHeight=40;
   this.classList = {toggle: (name, value) => {if(value)this.classList.add(name);else this.classList.remove(name);}, add: name => {this.className += ' ' + name;}, remove: name => {
    this.className = this.className.split(' ').filter(x => x !== name).join(' ');
   }};
  }
  set textContent(value) {this._text = String(value); this.children = [];}
  get textContent() {return this._text + this.children.map(c => typeof c === 'string' ? c : c.textContent).join('');}
  append(...children) {for (const c of children) {if (typeof c !== 'string') c.parent = this; this.children.push(c);}}
  prepend(...children) {for (const c of children) if (typeof c !== 'string') c.parent = this; this.children.unshift(...children);}
  replaceChildren(...children) {this._text = ''; this.children = []; this.append(...children);}
  setAttribute(key, value) {this.attributes[key] = value;}
  addEventListener(name, listener) {this.listeners ??= {}; (this.listeners[name] ??= []).push(listener);}
  dispatchEvent(event) {for (const listener of this.listeners?.[event.type] || []) listener(event);}
  focus() {} scrollIntoView() {} close() {this.open=false;} show() {this.open=true;} showModal() {this.open=true;}
  remove() {if (this.parent) this.parent.children = this.parent.children.filter(c => c !== this);}
  querySelectorAll(selector) {
   const matches = [];
   const visit = el => {for (const c of el.children) if (typeof c !== 'string') {
    if (selector === c.tagName || (selector[0] === '.' && c.className.split(' ').includes(selector.slice(1)))) matches.push(c);
    visit(c);
   }};
   visit(this); return matches;
  }
  querySelector(selector) {return this.querySelectorAll(selector)[0] || null;}
 }
 function harness() {
  const elements = new Map(), storage = new Map(), calls = [], timers = new Map(), absent = new Set();
  let timer = 0, confirmations = 0, confirmResult = false;
  const el = id => {if (!elements.has(id)) elements.set(id, new Element()); return elements.get(id);};
  const shortcut = new Element('button'); shortcut.dataset.prompt = 'Unreviewed shortcut';
  const h = {el, storage, calls, shortcut, route: () => {throw new Error('Unexpected fixture request.');}};
  h.tick = () => {const callbacks=[...timers.values()];timers.clear();for(const callback of callbacks)callback();};
  const context = vm.createContext({console, TextDecoder, TextEncoder, URL, crypto: webcrypto,
   document: {getElementById: id => absent.has(id) ? null : el(id), createElement: tag => new Element(tag),
    querySelectorAll: selector => selector === '[data-prompt]' && !absent.has('weekly') ? [shortcut] : []},
   window: {matchMedia: () => ({matches:false,addEventListener(){}}), addEventListener() {}, prompt: () => null, confirm: () => {confirmations++; return confirmResult;}},
   navigator: {clipboard: {writeText: async () => {}}},
   sessionStorage: {getItem: key => storage.get(key) || null,
    setItem: (key, value) => storage.set(key, String(value)), removeItem: key => storage.delete(key)},
   setTimeout: fn => {timers.set(++timer, fn); return timer;}, clearTimeout: id => timers.delete(id),
   bridge: {request: async (url, body) => {
    const call = {method: body === undefined ? 'GET' : 'POST', path: url, body: body === undefined ? null : clone(body)};
    calls.push(call); return h.route(call);
   }}, fetch: () => {throw new Error('The VM must not access a network.');}});
  vm.runInContext(source.slice(0, startup), context, {filename: appPath});
  h.run = code => vm.runInContext(code, context);
  h.read = code => clone(h.run(code));
  h.run('api=(url,body)=>bridge.request(url,body)')
  el('model').textContent='fixture';el('provider').textContent='https://provider.invalid';;
  h.init = c => {
   context.fixture = c;
   h.run(`current=fixture;selected=new Set();report=false;revision=null;activeRun=null;lastSubmission=null;opening=false;
    draftPrefix='pocketchat.draft.v1:${workspace}:browser:';viewKey=draftPrefix+'current';receiptKey='${pendingKey}';
    draftReady=true;restoreDraft();if(current)renderConversation(current);busy(false);`);
  };
  // Explicitly model detached welcome children; other tests retain their controlled DOM.
  h.removeWelcome = () => absent.add('weekly');
  h.edit = text => {el('prompt').value = text; h.run('changedDraft()');};
  h.draft = id => JSON.parse(storage.get('pocketchat.draft.v1:' + workspace + ':browser:' + id) || 'null');
  h.confirm = value => {confirmResult = value;};
  h.confirmations = () => confirmations;
  h.noPosts = () => assert.deepEqual(calls.filter(c => c.method !== 'GET'), [], 'Legacy recovery must use GET only.');
  return h;
 }
 const tests = [];
 const test = (name, action) => tests.push({name, action});
 const csvModel=()=>({schema_version:'pocketchat-csv-preview.v1',source:{id:SID,conversation_id:A,name:'table.csv',sha256:'c'.repeat(64),citation:'S1'},
  bom:true,total_rows:2,total_columns:2,selection:{columns:[0,1],row_start:1,row_end:2},headers:['ID','Text'],types:['text','text'],
  rows:[{row_number:2,values:['001','<script>literal</script>']},{row_number:3,values:['002',' two\nlines ']}]});
 const csvHarness=()=>{const h=harness(),c=conversation(A);c.sources=[{id:SID,name:'table.csv',bytes:80,sha256:'c'.repeat(64)}];h.init(c);return h;};
 test('csv preview opens exact source as inert table without selection or sending',async()=>{
  const h=csvHarness();h.route=call=>{assert.equal(call.path,'/api/conversations/'+A+'/sources/'+SID+'/csv');return csvModel();};
  assert.equal(typeof h.run('typeof viewCsv'), 'string');assert.equal(h.run('typeof viewCsv'),'function');
  h.el('consent').checked=true;await h.run("viewCsv('"+A+"','"+SID+"')");
  assert.equal(h.el('csv-dialog').open,true);assert.equal(h.el('csv-table').querySelectorAll('table').length,1);
  assert.ok(h.el('csv-table').textContent.includes('<script>literal</script>'));assert.equal(h.el('csv-table').querySelectorAll('script').length,0);
  assert.match(h.el('csv-meta').textContent,/BOM/);assert.ok(h.el('csv-meta').textContent.includes('c'.repeat(64)));
  assert.deepEqual(h.read('[...selected]'),[]);assert.equal(h.el('consent').checked,true);h.noPosts();
 });
 test('csv preview explicit selection pins source hash and keeps provider draft untouched',async()=>{
  const h=csvHarness();h.route=()=>csvModel();h.edit('Saved draft');await h.run("viewCsv('"+A+"','"+SID+"')");
  h.el('csv-columns').value='1,0';h.el('csv-start').value='2';h.el('csv-end').value='2';
  h.route=call=>{assert.deepEqual(call.body,{source_sha256:'c'.repeat(64),columns:[1,0],row_start:2,row_end:2});
   return {...csvModel(),selection:{columns:[1,0],row_start:2,row_end:2},headers:['Text','ID'],rows:[{row_number:3,values:[' two\nlines ','002']}]};};
  await h.el('csv-apply').onclick();assert.ok(h.el('csv-table').textContent.includes('002'));
  assert.equal(h.el('prompt').value,'Saved draft');assert.equal(h.draft(A).prompt,'Saved draft');
  assert.equal(h.calls.filter(c=>c.method==='POST').length,1);
 });
 test('csv preview preserves non-leading BOM header as admitted source text',async()=>{
  const h=csvHarness();h.route=()=>({...csvModel(),headers:['ID','\ufeff']});
  await h.run("viewCsv('"+A+"','"+SID+"')");assert.equal(h.el('csv-table').querySelectorAll('table').length,1);h.noPosts();
 });
 test('csv preview close navigation and overlapping reads discard late replies',async()=>{
  for(const action of ['close','navigate','replace']){
   const h=csvHarness(),held=deferred();h.route=async()=>{await held.promise;return csvModel();};
   const pending=h.run("viewCsv('"+A+"','"+SID+"')");
   if(action==='close')h.el('csv-close').onclick();
   if(action==='navigate'){h.route=call=>conversation(B);await h.run("openConversation('"+B+"')");}
   if(action==='replace'){h.el('csv-close').onclick();h.route=()=>({...csvModel(),rows:[]});await h.run("viewCsv('"+A+"','"+SID+"')");}
   held.resolve();await pending;assert.equal(h.el('csv-table').textContent.includes('001'),false);h.noPosts();
  }
 });
 test('csv preview identity errors and explicit retry never render foreign data',async()=>{
  const h=csvHarness();h.route=()=>({...csvModel(),source:{...csvModel().source,id:B}});
  await h.run("viewCsv('"+A+"','"+SID+"')");assert.equal(h.el('csv-table').textContent,'');assert.match(h.el('csv-status').textContent,/identity/i);
  h.route=()=>csvModel();await h.el('csv-reload').onclick();assert.ok(h.el('csv-table').textContent.includes('001'));
  h.el('csv-columns').value='';await h.el('csv-apply').onclick();assert.equal(h.calls.filter(c=>c.method==='POST').length,0);
 });
 const writingCatalog={templates:[{id:'email',title:'Email draft',sections:['Subject','Message']},
  {id:'weekly-report',title:'Weekly report',sections:['Progress','Risks']}],tones:['neutral','concise']};
 const writingHarness=()=>{
  const h=harness();h.init(conversation(A));h.edit('Original brief');
  assert.equal(typeof h.el('writing-open').onclick,'function','Writing brief requires an explicit opener.');
  h.route=call=>{assert.equal(call.path,'/api/writing-briefs');return call.method==='GET'?writingCatalog:{prompt:'Composed exact brief'};};
  return h;
 };
 test('writing brief composes only after apply and preserves sources without consent',async()=>{
  const h=writingHarness();h.run("selected.add('"+SID+"')");h.el('consent').checked=true;
  await h.el('writing-open').onclick();
  assert.equal(h.el('writing-dialog').open,true);assert.equal(h.el('writing-brief').value,'Original brief');
  assert.equal(h.el('prompt').value,'Original brief');assert.equal(h.calls.filter(c=>c.method==='POST').length,0);
  h.el('writing-template').value='email';h.el('writing-audience').value='Managers';h.el('writing-tone').value='concise';
  await h.el('writing-apply').onclick();
  assert.deepEqual(h.calls.at(-1).body,{template:'email',audience:'Managers',tone:'concise',brief:'Original brief'});
  assert.equal(h.el('prompt').value,'Composed exact brief');assert.equal(h.el('consent').checked,false);
  assert.equal(h.read('report'),true);assert.equal(h.read('revision'),null);assert.deepEqual(h.read('[...selected]'),[SID]);
  assert.equal(h.el('writing-dialog').open,false);assert.equal(h.draft(A).prompt,'Composed exact brief');
 });
 test('writing brief composed text survives refresh as editable ordinary draft',async()=>{
  const h=writingHarness();await h.el('writing-open').onclick();await h.el('writing-apply').onclick();
  h.run("$('prompt').value='';restoreDraft()");assert.equal(h.el('prompt').value,'Composed exact brief');
  h.edit('Edited composed brief');assert.equal(h.draft(A).prompt,'Edited composed brief');assert.equal(h.el('consent').checked,false);
 });
 test('writing brief cancellation and failed composition preserve original text',async()=>{
  const h=writingHarness();await h.el('writing-open').onclick();h.el('writing-brief').value='Dialog only';
  h.el('writing-close').onclick();assert.equal(h.el('prompt').value,'Original brief');
  await h.el('writing-open').onclick();h.route=call=>{if(call.method==='GET')return writingCatalog;throw new Error('Brief too long.');};
  await h.el('writing-apply').onclick();assert.equal(h.el('prompt').value,'Original brief');
  assert.match(h.el('writing-status').textContent,/Brief too long/);assert.equal(h.el('writing-dialog').open,true);
 });
 test('writing brief blocked during revision archive branch pending or active run',async()=>{
  for(const condition of ["setReport(true,'"+'1'.repeat(32)+"')","current.archived=true","branchFrom='branch'",'lastSubmission={}',"activeRun='run'"]){
   const h=writingHarness();h.run(condition);h.run('busy(false)');assert.equal(h.el('writing-open').disabled,true);
   await h.el('writing-open').onclick();assert.equal(h.calls.length,0);assert.equal(h.el('prompt').value,'Original brief');
  }
 });
 test('writing brief delayed catalog cannot open after navigation or cancel',async()=>{
  const h=writingHarness(),gate=deferred();h.route=()=>gate.promise;
  const loading=h.el('writing-open').onclick();h.init(conversation(B));gate.resolve(writingCatalog);await loading;
  assert.equal(Boolean(h.el('writing-dialog').open),false);assert.equal(h.el('prompt').value,'');
 });
 test('writing brief delayed composition cannot overwrite changed draft or another conversation',async()=>{
  for(const change of [h=>h.edit('New draft'),h=>h.init(conversation(B)),h=>h.el('writing-close').onclick()]){
   const h=writingHarness();await h.el('writing-open').onclick();const gate=deferred();h.route=()=>gate.promise;
   const applying=h.el('writing-apply').onclick();change(h);const before=h.el('prompt').value;
   gate.resolve({prompt:'Stale composed text'});await applying;assert.equal(h.el('prompt').value,before);
  }
 });
 test('writing brief exact fields invalidate in flight composition without sending',async()=>{
  const h=writingHarness();await h.el('writing-open').onclick();const gate=deferred();h.route=()=>gate.promise;
  const applying=h.el('writing-apply').onclick();h.el('writing-audience').value='Changed audience';
  gate.resolve({prompt:'Stale audience'});await applying;assert.equal(h.el('prompt').value,'Original brief');
  assert.equal(h.calls.filter(c=>c.path.includes('/runs')||c.path.includes('/confirmed')).length,0);
 });
 test('writing brief storage failure keeps an explicit copy warning instead of success',async()=>{
  const h=writingHarness();await h.el('writing-open').onclick();h.el('writing-brief').value='New dialog-only requirements';
  h.run("sessionStorage.setItem=()=>{throw new Error('Storage unavailable.');}");
  await h.el('writing-apply').onclick();
  assert.equal(h.el('prompt').value,'Composed exact brief');assert.equal(h.el('consent').checked,false);
  assert.equal(h.draft(A).prompt,'Original brief');
  assert.match(h.el('notice').textContent,/could not be saved/i);assert.match(h.el('notice').textContent,/copy.*before/i);
  assert.doesNotMatch(h.el('notice').textContent,/then confirm before sending/);
  assert.equal(h.calls.filter(c=>c.path.includes('/runs')||c.path.includes('/confirmed')).length,0);
 });
 const AID='1'.repeat(32), NEW_AID='2'.repeat(32);
 const reportCopy=(id=AID,content='Saved report',cid=A)=>({id,cid,content,sources:[],predecessor:id===NEW_AID?AID:null});
 const previewButton=(h,index=0)=>h.el('artifacts').children[index].querySelectorAll('button').find(b=>b.textContent==='Preview');
 const reportHarness=()=>{
  const h=harness(),a=conversation(A);a.artifacts=[{id:AID,created:1},{id:NEW_AID,created:2}];h.init(a);return h;
 };
 const block=(text,start=0,id='block-1',kind='paragraph')=>({id,kind,start,end:start+[...text].length,text});
 const documentCopy=(id=AID,text='Saved report')=>({schema_version:'pocketchat-report-document.v1',conversation_id:A,
  version_id:id,predecessor:id===NEW_AID?AID:null,content_sha256:createHash('sha256').update(text).digest('hex'),sources:[],
  blocks:[block(text)],comparison:id===NEW_AID?{base_version_id:AID,changes:[{kind:'equal',before:[block(text)],after:[block(text)]}]}:null});
 const documentButton=h=>h.el('report-document-open');
 const requireDocument=h=>assert.equal(typeof documentButton(h).onclick,'function','Structure & changes needs an explicit button handler.');
 const readyDocument=async(h,id=AID,text='Saved report')=>{
  requireDocument(h);h.route=call=>call.path.endsWith('/view')?reportCopy(id,text):documentCopy(id,text);
  await previewButton(h,id===AID?0:1).onclick();
 };
 const targetHash=text=>createHash('sha256').update(text).digest('hex');
 const targetHarness=async()=>{
  const h=harness(),c=conversation(A);c.artifacts=[{id:AID,created:2}];c.sources=[{id:SID,name:'source',bytes:1,sha256:'1'.repeat(64)}];
  h.init(c);h.run('databaseVersion=6');h.edit('Replace only this block');h.run("selected.add('"+SID+"')");
  await readyDocument(h);await documentButton(h).onclick();return h;
 };
 const targetButton=h=>h.el('report-document').querySelectorAll('.report-target-action')[0];
 const pickTarget=async h=>{assert.ok(targetButton(h),'Each current non-separator block needs a Revise this block action.');await targetButton(h).onclick();};
 const targetRoute=(h,extra=()=>undefined)=>call=>{
  const result=extra(call);if(result!==undefined)return result;
  if(call.path==='/api/conversations/'+A)return h.read('current');
  if(call.path.endsWith('/view'))return reportCopy();
  if(call.path.endsWith('/document'))return documentCopy();
  if(call.path.endsWith('/preview'))return {confirmation:'c'.repeat(64),model_revision:null,prepared_payload:{messages:[{role:'user',content:'Exact target envelope'}]},context_manifest:{sources:[]}};
  throw new Error('Unexpected target request: '+call.path);
 };
 test('report target exact selection persists digest and text without changing sources',async()=>{
  const h=await targetHarness();h.el('consent').checked=true;await pickTarget(h);
  const target=h.read('reportTarget');assert.deepEqual(target,{schema_version:'pocketchat-report-target.v1',version_id:AID,block_id:'block-1',content_sha256:targetHash('Saved report'),block_sha256:targetHash('Saved report')});
  assert.equal(h.el('report-target-text').textContent,'Saved report');assert.ok(h.el('report-target-meta').textContent.includes(target.block_sha256));
  assert.equal(h.el('report-target').hidden,false);assert.equal(h.el('consent').checked,false);
  assert.deepEqual(h.read('[...selected]'),[SID]);assert.deepEqual(h.draft(A).report_target,target);assert.equal(h.draft(A).report_target_text,'Saved report');
  assert.equal(h.el('report-preview').open,false);h.noPosts();
 });
 test('report target send must preview then explicitly confirm the exact descriptor',async()=>{
  const h=await targetHarness();await pickTarget(h);h.route=targetRoute(h,call=>{if(call.path.endsWith('/confirmed')){const e=new Error('Captured dispatch');e.status=400;throw e;}});
  h.el('consent').checked=true;await h.run("$('composer').onsubmit({preventDefault(){}})");
  assert.equal(h.calls.filter(c=>c.path.endsWith('/confirmed')).length,0);assert.equal(h.el('context-preview').open,true);assert.equal(h.el('consent').checked,false);
  assert.ok(h.el('context-payload').textContent.includes('Exact target envelope'));
  h.el('consent').checked=true;await h.run("$('composer').onsubmit({preventDefault(){}})");
  const sends=h.calls.filter(c=>c.path.endsWith('/confirmed'));assert.equal(sends.length,1);assert.deepEqual(sends[0].body.message.report_target,h.read('reportTarget'));
 });
 test('report target changes invalidate preview and consent while preserving source selection',async()=>{
  const h=await targetHarness();await pickTarget(h);h.route=targetRoute(h);await h.run('previewRequest()');h.el('consent').checked=true;
  h.edit('Changed instructions');assert.equal(h.read('contextReview'),null);assert.equal(h.el('consent').checked,false);assert.equal(h.el('context-preview').open,false);
  assert.deepEqual(h.read('[...selected]'),[SID]);assert.ok(h.read('reportTarget'));
 });
 test('report target identity participates in request key and retry original body',async()=>{
  const h=await targetHarness();await pickTarget(h);const target=h.read('reportTarget');
  const first=h.run('requestKey(current.id,requestBody())');h.run("reportTarget={...reportTarget,block_sha256:'0'.repeat(64)}");
  assert.notEqual(h.run('requestKey(current.id,requestBody())'),first);
  h.run('fixtureRetry='+JSON.stringify({request:{prompt:'Retry fragment',intent:'report',source_ids:[SID],revision_id:AID,report_target:target},error:'Failed'}));
  h.run('showFailure(fixtureRetry)');await h.el('notice').querySelectorAll('button')[0].onclick();
  assert.deepEqual(h.read('reportTarget'),target);assert.equal(h.el('consent').checked,false);assert.deepEqual(h.read('requestBody().report_target'),target);h.noPosts();
 });
 test('report target stale reload remains visible clearable and refuses whole report send',async()=>{
  const h=await targetHarness();await pickTarget(h);h.run("current.artifacts=[{id:'"+NEW_AID+"',created:3},{id:'"+AID+"',created:2}];restoreDraft()");
  assert.equal(h.el('report-target').hidden,false);assert.ok(h.el('report-target-meta').textContent.includes(AID));
  h.el('consent').checked=true;h.route=targetRoute(h);await h.run("$('composer').onsubmit({preventDefault(){}})");
  assert.equal(h.calls.filter(c=>c.method==='POST').length,0);assert.match(h.el('notice').textContent,/stale|latest|target/i);
  await h.el('leave-report-target').onclick();assert.equal(h.read('reportTarget'),null);assert.equal(h.el('report-target').hidden,true);assert.equal(h.el('prompt').value,'Replace only this block');assert.deepEqual(h.read('[...selected]'),[SID]);
 });
 test('report target read only history archive pending and separator have no selectable action',async()=>{
  for(const condition of ['old','archive','pending','busy','separator']){
   const h=await targetHarness();
   if(condition==='old')h.run("current.artifacts.unshift({id:'"+NEW_AID+"',created:3})");
   if(condition==='archive')h.run('current.archived=true');
   if(condition==='pending')h.run("current.runs=[{status:'running'}]");
   if(condition==='busy')h.run('mutation=true');
   const model=documentCopy();if(condition==='separator')model.blocks[0].kind='separator';h.route=()=>model;
   await documentButton(h).onclick();assert.equal(h.el('report-document').querySelectorAll('.report-target-action').filter(b=>!b.disabled).length,0,condition);h.noPosts();
  }
 });
 test('report target delayed selection hash cannot cross close or navigation',async()=>{
  const h=await targetHarness();const button=targetButton(h);assert.ok(button);
  const pending=button.onclick();h.el('close-preview').onclick();await pending;assert.equal(h.read('reportTarget'),null);h.noPosts();
 });
 test('report target delayed preview cannot confirm a replaced target or model',async()=>{
  for(const change of ['target','model']){
   const h=await targetHarness();await pickTarget(h);const held=deferred();h.route=targetRoute(h,call=>call.path.endsWith('/preview')?held.promise:undefined);
   const pending=h.run('previewRequest()');await settle();
   if(change==='target')h.run("reportTarget={...reportTarget,block_sha256:'0'.repeat(64)}");else h.run('displayedModelRevision=42');
   held.resolve({confirmation:'a'.repeat(64),model_revision:null});await pending;
   assert.equal(h.read('contextReview'),null);assert.equal(h.el('consent').checked,false);assert.notEqual(h.el('context-preview').open,true);
  }
 });
 test('report target upgrade is explicit and failures preserve target draft and old mode',async()=>{
  const h=await targetHarness();await pickTarget(h);h.run('databaseVersion=5;renderReportTarget()');const draft=h.draft(A);
  assert.equal(h.el('report-upgrade').hidden,false);h.route=()=>{throw new Error('Backup readback failed');};
  await h.el('report-upgrade').onclick();assert.equal(h.read('databaseVersion'),5);assert.deepEqual(h.draft(A),draft);
  assert.match(h.el('notice').textContent,/Backup readback failed/);assert.deepEqual(h.calls.filter(c=>c.method==='POST').map(c=>[c.path,c.body]),[['/api/report-upgrade',{}]]);
  h.route=call=>{assert.equal(call.path,'/api/report-upgrade');return {database_version:6,upgraded:true};};
  await h.el('report-upgrade').onclick();assert.equal(h.read('databaseVersion'),6);assert.equal(h.el('report-upgrade').hidden,true);assert.deepEqual(h.draft(A),draft);
 });
 test('report target uncertain submission preserves original target receipt across recovery',async()=>{
  const h=await targetHarness();await pickTarget(h);h.route=targetRoute(h,call=>{if(call.path.endsWith('/confirmed'))throw new Error('Lost response');});
  await h.run('previewRequest()');h.el('consent').checked=true;await h.run("$('composer').onsubmit({preventDefault(){}})");
  const saved=JSON.parse(h.storage.get(pendingKey));assert.deepEqual(saved.body.report_target,h.read('reportTarget'));
  await h.el('notice').querySelectorAll('button')[0].onclick();
  const sends=h.calls.filter(c=>c.path.endsWith('/confirmed'));assert.equal(sends.length,2);assert.deepEqual(sends[1].body,sends[0].body);
 });
 test('report target missing original confirmation can never recover via plain runs',async()=>{
  const h=await targetHarness();await pickTarget(h);h.run('lastSubmission={cid:current.id,body:requestBody()}');h.route=()=>{throw new Error('Must not post');};
  await h.run('dispatchPending()');assert.equal(h.calls.filter(c=>c.method==='POST').length,0);assert.equal(h.read('lastSubmission'),null);assert.ok(h.read('reportTarget'));
 });
 test('report target malformed restored descriptor is visible and cannot dispatch',async()=>{
  const h=await targetHarness();await pickTarget(h);const draft=h.draft(A);draft.report_target.extra_offset=12;
  h.storage.set('pocketchat.draft.v1:'+workspace+':browser:'+A,JSON.stringify(draft));h.run('restoreDraft()');
  h.route=targetRoute(h);await h.run('previewRequest()');assert.equal(h.calls.filter(c=>c.method==='POST').length,0);assert.equal(h.el('report-target').hidden,false);assert.equal(h.read('contextReview'),null);
 });
 test('report target actual model fragment is labeled separately from full saved report',async()=>{
  const h=harness(),c=conversation(A);c.artifacts=[{id:AID,run_id:RID,created:2}];c.messages=[{id:'1',role:'assistant',content:'Just the replacement',run_id:RID}];
  h.route=()=>({conversation_id:A,request:{report_target:{version_id:AID}}});h.init(c);await settle();
  assert.match(h.el('messages').textContent,/Just the replacement/);assert.match(h.el('messages').textContent,/Replacement text.*one selected block/);
  assert.match(h.el('messages').textContent,/View full saved report/);h.noPosts();
 });
 test('report target restored conversation clears previous request preview content',async()=>{
  const h=await targetHarness();await pickTarget(h);h.route=targetRoute(h);await h.run('previewRequest()');
  assert.equal(h.el('context-preview').open,true);h.run('restoreDraft()');
  assert.equal(h.el('context-preview').open,false);assert.equal(h.el('context-payload').textContent,'');assert.equal(h.el('context-manifest').textContent,'');assert.equal(h.read('contextReview'),null);
 });
 test('report target retry preserves the already verified exact original selected text',async()=>{
  const h=await targetHarness();await pickTarget(h);const target=h.read('reportTarget');
  h.run('fixtureRetry='+JSON.stringify({request:{prompt:'Retry fragment',intent:'report',source_ids:[SID],revision_id:AID,report_target:target},error:'Failed'}));
  h.run('showFailure(fixtureRetry)');await h.el('notice').querySelectorAll('button')[0].onclick();
  assert.equal(h.el('report-target-text').textContent,'Saved report');assert.equal(h.draft(A).report_target_text,'Saved report');h.noPosts();
 });
 const reviewButton=h=>h.el('report-review-open');
 const reviewCopy=(id=AID,text='Saved report')=>({schema_version:'pocketchat-report-review.v1',conversation_id:A,version_id:id,
  content_sha256:targetHash(text),sources:[],materials:[],notice:'Manual review is not fact verification. Temporary marks reset when this preview closes.',
  checks:['dates','owners','numbers','conclusions','requirements'].map(id=>({id,label:id,guidance:'Check against original material.'}))});
 const readyReview=async(h,id=AID,text='Saved report',model=reviewCopy(id,text))=>{
  assert.equal(typeof reviewButton(h).onclick,'function','Fact review needs an explicit handler.');
  h.route=call=>call.path.endsWith('/view')?reportCopy(id,text):model;
  await previewButton(h,id===AID?0:1).onclick();
 };
 test('report review is lazy and offers five temporary manual checks without sends',async()=>{
  const h=reportHarness(),held=deferred();assert.equal(typeof reviewButton(h).onclick,'function');h.route=()=>held.promise;
  const pending=previewButton(h).onclick();assert.equal(reviewButton(h).hidden,true);
  await reviewButton(h).onclick();assert.equal(h.calls.length,1);held.resolve(reportCopy());await pending;
  assert.equal(reviewButton(h).hidden,false);assert.equal(h.calls.length,1);h.route=()=>reviewCopy();
  await reviewButton(h).onclick();const region=h.el('report-review'),boxes=region.querySelectorAll('input');
  assert.equal(boxes.length,5);assert.ok(boxes.every(b=>!b.checked&&b.type==='checkbox'));
  assert.equal(region.querySelectorAll('label').length,5);assert.match(region.textContent,/manual|not.*verification/i);
  boxes[0].checked=true;boxes[0].onchange();assert.match(h.el('report-review-status').textContent,/1.*5/);
  for(const b of boxes){b.checked=true;b.onchange();}assert.match(h.el('report-review-status').textContent,/not.*verified|not.*verification/i);h.noPosts();
 });
 test('report review shows full original material as inert text with frozen identities',async()=>{
  const text='<script>evil()</script> 🙂 12 pending',source={id:SID,citation:'S1',name:'notes.txt',sha256:targetHash(text)};
  const h=reportHarness(),model=reviewCopy();model.sources=[source];model.materials=[{...source,text}];
  await readyReview(h);h.route=call=>call.path.endsWith('/view')?{...reportCopy(),sources:[source]}:model;
  await previewButton(h).onclick();await reviewButton(h).onclick();const region=h.el('report-review');
  assert.ok(region.textContent.includes(text));assert.ok(region.textContent.includes(source.sha256));
  assert.ok(region.textContent.includes('S1'));assert.equal(region.querySelectorAll('script').length,0);h.noPosts();
 });
 test('report review reset on close reopen and version change never persists marks',async()=>{
  const h=reportHarness();await readyReview(h);await reviewButton(h).onclick();
  const box=h.el('report-review').querySelectorAll('input')[0];box.checked=true;box.onchange();
  const before=[...h.storage];h.run('closeReportPreview()');assert.equal(h.el('report-review').textContent,'');
  assert.equal(reviewButton(h).hidden,true);await readyReview(h);await reviewButton(h).onclick();
  assert.ok(h.el('report-review').querySelectorAll('input').every(b=>!b.checked));assert.deepEqual([...h.storage],before);
  await readyReview(h,NEW_AID);await reviewButton(h).onclick();assert.ok(h.el('report-review').textContent.includes(NEW_AID));
  assert.ok(h.el('report-review').querySelectorAll('input').every(b=>!b.checked));h.noPosts();
 });
 test('report review refuses foreign identity digest checks and material mismatch before rendering',async()=>{
  for(const mutate of [m=>m.conversation_id=B,m=>m.version_id=NEW_AID,m=>m.content_sha256='0'.repeat(64),
   m=>m.checks.pop(),m=>m.materials.push({text:'Private unexpected'}),m=>m.schema_version='other']){
   const h=reportHarness(),model=reviewCopy();mutate(model);await readyReview(h,AID,'Saved report',model);
   await reviewButton(h).onclick();assert.equal(h.el('report-review').textContent,'');
   assert.match(h.el('report-review-status').textContent,/unavailable|invalid|mismatch/i);h.noPosts();
  }
 });
 test('report review local read failure can retry while preserving draft and consent',async()=>{
  const h=reportHarness();await readyReview(h);h.edit('Keep my draft');h.el('consent').checked=true;
  h.route=()=>{throw new Error('PRIVATE source response');};await reviewButton(h).onclick();
  assert.match(h.el('report-review-status').textContent,/unavailable/i);assert.doesNotMatch(h.el('report-review-status').textContent,/PRIVATE/);
  assert.equal(h.el('prompt').value,'Keep my draft');assert.equal(h.el('consent').checked,true);
  h.route=()=>reviewCopy();await reviewButton(h).onclick();assert.equal(h.el('report-review').hidden,false);h.noPosts();
 });
 test('report review late success and error cannot return after close navigation or newer version',async()=>{
  for(const mode of ['close','navigate','newer'])for(const failure of [false,true]){
   const h=reportHarness(),held=deferred();await readyReview(h);h.route=async()=>{await held.promise;if(failure)throw new Error('PRIVATE stale');return reviewCopy();};
   const pending=reviewButton(h).onclick();
   if(mode==='newer'){await readyReview(h,NEW_AID);await reviewButton(h).onclick();}
   else if(mode==='close')h.run('closeReportPreview()');else{h.route=()=>conversation(B);await h.run('openConversation("'+B+'")');}
   const saved=h.el('report-review').textContent;held.resolve();await pending;
   assert.equal(h.el('report-review').textContent,saved);assert.doesNotMatch(h.el('report-review-status').textContent,/PRIVATE/);h.noPosts();
  }
 });
 test('report document is lazy and unavailable until the exact body is read',async()=>{
  const h=reportHarness(),held=deferred();requireDocument(h);h.route=()=>held.promise;
  const pending=previewButton(h).onclick();
  assert.equal(documentButton(h).hidden,true);assert.equal(documentButton(h).disabled,true);
  await documentButton(h).onclick();assert.equal(h.calls.length,1);
  held.resolve(reportCopy());await pending;
  assert.equal(documentButton(h).hidden,false);assert.equal(documentButton(h).disabled,false);
  assert.equal(h.calls.filter(c=>c.path.endsWith('/document')).length,0);h.noPosts();
 });
 test('report document renders exact inert Unicode text and block identities',async()=>{
  const text='# Quarterly review 🙂\r\n\n<script>globalThis.pwned=1</script> [open](javascript:alert(1)) & <img onerror=alert(1)>\n';
  const h=reportHarness();await readyDocument(h,AID,text);await documentButton(h).onclick();
  const region=h.el('report-document'),texts=region.querySelectorAll('.report-block-text');
  assert.equal(texts.map(e=>e.textContent).join(''),text);
  assert.ok(region.textContent.includes('block-1'));assert.ok(region.textContent.includes('paragraph'));
  assert.equal(region.querySelectorAll('script').length,0);assert.equal(region.querySelectorAll('img').length,0);
  assert.equal(region.querySelectorAll('a').length,0);assert.equal(h.run('globalThis.pwned'),undefined);
  assert.match(region.textContent,/first version|no predecessor/i);h.noPosts();
 });
 test('report document comparison labels exact before and after versions',async()=>{
  const h=reportHarness(),model=documentCopy(NEW_AID,'Same\nAdded\nNew\n');
  const same=block('Same\n',0,'same'),added=block('Added\n',5,'added'),old=block('Old\n',12,'old'),replacement=block('New\n',11,'new');
  model.blocks=[same,added,replacement];model.comparison.changes=[
   {kind:'equal',before:[same],after:[same]}, {kind:'insert',before:[],after:[added]},
   {kind:'delete',before:[block('Remove\n',5,'remove')],after:[]}, {kind:'replace',before:[old],after:[replacement]}];
  await readyDocument(h,NEW_AID,model.blocks.map(b=>b.text).join(''));h.route=()=>model;await documentButton(h).onclick();
  const text=h.el('report-document').textContent;
  for(const label of ['Added','Removed','Replaced','Unchanged','Before','After',AID,NEW_AID])assert.ok(text.includes(label),label);
  const currentBlocks=h.el('report-document').querySelectorAll('.report-current')[0];
  assert.equal(currentBlocks.querySelectorAll('.report-block-text').map(e=>e.textContent).join(''),'Same\nAdded\nNew\n');h.noPosts();
 });
 test('report document identical versions explain no text changes',async()=>{
  const h=reportHarness();await readyDocument(h,NEW_AID);const model=documentCopy(NEW_AID);
  model.comparison.changes[0].before[0].id='ambiguous-old-identity';h.route=()=>model;await documentButton(h).onclick();
  assert.match(h.el('report-document').textContent,/no text changes/i);h.noPosts();
 });
 test('report document local failure retries without changing body draft consent or selection',async()=>{
  const h=reportHarness();await readyDocument(h);h.edit('Keep this draft');h.el('consent').checked=true;h.run("selected.add('source-kept')");
  const body=h.el('preview-content').textContent;h.el('document-notice').textContent='Unrelated notice';
  h.route=()=>{throw new Error('Bounded comparison refusal');};await documentButton(h).onclick();
  assert.match(h.el('report-document-status').textContent,/unavailable|could not/i);
  assert.doesNotMatch(h.el('report-document-status').textContent,/Bounded comparison refusal/);
  assert.equal(documentButton(h).disabled,false);assert.equal(h.el('report-document').textContent,'');
  h.route=()=>documentCopy();await documentButton(h).onclick();
  assert.equal(h.el('preview-content').textContent,body);assert.equal(h.el('prompt').value,'Keep this draft');
  assert.equal(h.el('consent').checked,true);assert.deepEqual(h.read('[...selected]'),['source-kept']);
  assert.equal(h.el('document-notice').textContent,'Unrelated notice');h.noPosts();
 });
 test('report document rejects schema CID AID predecessor and comparison base mismatches',async()=>{
  const variants=[{schema_version:'future'}, {conversation_id:B}, {version_id:AID}, {predecessor:null},
   {comparison:{base_version_id:NEW_AID,changes:[]}}, {comparison:null}];
  for(const variant of variants){
   const h=reportHarness();await readyDocument(h,NEW_AID);h.route=()=>({...documentCopy(NEW_AID),...variant});await documentButton(h).onclick();
   assert.equal(h.el('report-document').textContent,'');assert.match(h.el('report-document-status').textContent,/identity mismatch|invalid/i);
   assert.equal(h.el('preview-content').textContent,'Saved report');h.noPosts();
  }
 });
 test('report document budget refusal names HTTP 413 without leaking response text',async()=>{
  const h=reportHarness();await readyDocument(h);
  h.route=()=>{const error=new Error('Private lineage or source details');error.status=413;throw error;};
  await documentButton(h).onclick();
  assert.match(h.el('report-document-status').textContent,/Report structure budget exceeded/);
  assert.doesNotMatch(h.el('report-document-status').textContent,/Private lineage|source details/);
  assert.equal(h.el('preview-content').textContent,'Saved report');assert.equal(documentButton(h).disabled,false);h.noPosts();
 });
 test('report document rejects malformed spans foreign text and content hash before partial rendering',async()=>{
  for(const mutate of [m=>m.blocks[0].end++,m=>m.blocks[0].start++,m=>m.blocks[0].text='Other private text',
   m=>m.content_sha256='0'.repeat(64),m=>m.blocks[0].kind='html',m=>m.blocks=null]){
   const h=reportHarness();await readyDocument(h);const model=documentCopy();mutate(model);h.route=()=>model;
   await documentButton(h).onclick();assert.equal(h.el('report-document').textContent,'');
   assert.match(h.el('report-document-status').textContent,/invalid|mismatch/i);h.noPosts();
  }
 });
 test('report document delayed success and error cannot reopen after close or Escape',async()=>{
  for(const escape of [false,true])for(const fails of [false,true]){
   const h=reportHarness();await readyDocument(h);const held=deferred();
   h.route=()=>held.promise.then(()=>{if(fails)throw new Error('Old private error');return documentCopy();});
   const pending=documentButton(h).onclick();assert.match(h.el('report-document-status').textContent,/loading/i);
   if(escape)h.el('report-preview').dispatchEvent({type:'cancel'});else h.el('close-preview').onclick();
   held.resolve();await pending;assert.equal(h.el('report-preview').open,false);assert.equal(h.el('report-document').textContent,'');
   assert.equal(h.el('report-document-status').textContent,'');assert.equal(documentButton(h).hidden,true);h.noPosts();
  }
 });
 test('report document same version reopen ignores old comparison success and error',async()=>{
  for(const fails of [false,true]){
   const h=reportHarness();await readyDocument(h);const held=deferred();
   h.route=()=>held.promise.then(()=>{if(fails)throw new Error('Old private error');return documentCopy(AID,'Old private body');});
   const pending=documentButton(h).onclick();h.el('close-preview').onclick();await readyDocument(h);await documentButton(h).onclick();
   const saved=h.el('report-document').textContent;held.resolve();await pending;
   assert.equal(h.el('report-document').textContent,saved);assert.doesNotMatch(h.el('report-document-status').textContent,/Old private/);h.noPosts();
  }
 });
 test('report document navigation and new chat clear the temporary model',async()=>{
  for(const newChat of [false,true]){
   const h=reportHarness();await readyDocument(h);await documentButton(h).onclick();
   const held=deferred();h.route=call=>call.path.endsWith('/document')?held.promise:conversation(B);
   const pending=documentButton(h).onclick();
   if(newChat)h.el('new-chat').onclick();else await h.run("openConversation('"+B+"')");
   held.resolve(documentCopy());await pending;assert.equal(h.el('report-document').textContent,'');
   assert.equal(h.el('report-preview').open,false);assert.equal(documentButton(h).hidden,true);h.noPosts();
  }
 });
 test('report document newer preview owns its comparison when old response arrives last',async()=>{
  const h=reportHarness();await readyDocument(h);const held=deferred();h.route=()=>held.promise;
  const pending=documentButton(h).onclick();await readyDocument(h,NEW_AID);await documentButton(h).onclick();
  held.resolve(documentCopy());await pending;
  assert.ok(h.el('report-document').textContent.includes(NEW_AID));h.noPosts();
 });
 test('report document newer request owns loading status and result',async()=>{
  const h=reportHarness();await readyDocument(h);const held=deferred();h.route=()=>held.promise;
  const pending=documentButton(h).onclick();h.route=()=>documentCopy();await documentButton(h).onclick();
  const saved=h.el('report-document').textContent;held.resolve({...documentCopy(),conversation_id:B});await pending;
  assert.equal(h.el('report-document').textContent,saved);assert.doesNotMatch(h.el('report-document-status').textContent,/mismatch/i);h.noPosts();
 });
 test('report document cannot read after body identity mismatch or body read failure',async()=>{
  for(const fails of [false,true]){
   const h=reportHarness();requireDocument(h);h.route=()=>{if(fails)throw new Error('Body unavailable');return reportCopy(NEW_AID);};
   await previewButton(h).onclick();assert.equal(documentButton(h).hidden,true);assert.equal(documentButton(h).disabled,true);
   await documentButton(h).onclick();assert.equal(h.calls.filter(c=>c.path.endsWith('/document')).length,0);h.noPosts();
  }
 });
 test('report preview shows an exact historical version without changing the draft',async()=>{
  const h=reportHarness();h.run('current.archived=true');h.edit('Keep my unsent question');h.el('consent').checked=true;
  h.route=()=>reportCopy();await previewButton(h).onclick();
  assert.equal(h.el('report-preview').open,true);assert.equal(h.el('preview-content').textContent,'Saved report');
  assert.ok(h.el('report-preview-meta').textContent.includes(AID),'Show the exact saved version identity.');
  assert.equal(h.el('prompt').value,'Keep my unsent question');assert.equal(h.el('consent').checked,true);
  assert.deepEqual(h.read('[...selected]'),[]);h.noPosts();
 });
 test('report preview discards delayed success and error after switching conversations',async()=>{
  for(const fails of [false,true]){
   const h=reportHarness(),pending=deferred();
   h.route=call=>call.path.endsWith('/view')?pending.promise.then(()=>{if(fails)throw new Error('Old preview failed');return reportCopy();}):conversation(B);
   const old=previewButton(h).onclick();await h.run("openConversation('"+B+"')");
   h.el('document-notice').textContent='Current conversation notice';pending.resolve();await old;
   assert.equal(h.el('report-preview').open,false,'An old response must not open over another conversation.');
   assert.equal(h.el('preview-content').textContent,'');
   assert.equal(h.el('document-notice').textContent,'Current conversation notice');h.noPosts();
  }
 });
 test('report preview rejects an old card click while conversation opening is pending',async()=>{
  const h=reportHarness(),pending=deferred(),button=previewButton(h);
  h.route=call=>call.path.endsWith('/view')?reportCopy():pending.promise;
  const opening=h.run("openConversation('"+B+"')");await button.onclick();
  assert.equal(h.calls.filter(c=>c.path.endsWith('/view')).length,0);
  pending.resolve(conversation(B));await opening;h.noPosts();
 });
 test('report preview keeps the newer version when an older success arrives last',async()=>{
  const h=reportHarness(),first=deferred(),latest=deferred();
  h.route=call=>call.path.includes(AID)?first.promise:latest.promise;
  const old=previewButton(h).onclick(),next=previewButton(h,1).onclick();
  latest.resolve(reportCopy(NEW_AID,'Newer saved report'));await next;
  first.resolve(reportCopy(AID,'Stale report body'));await old;
  assert.equal(h.el('preview-content').textContent,'Newer saved report');
  assert.ok(h.el('report-preview-meta').textContent.includes(NEW_AID));h.noPosts();
 });
 test('report preview ignores an old error after close and same-version reopen',async()=>{
  const h=reportHarness(),pending=deferred();let calls=0;
  h.route=()=>++calls===1?pending.promise.then(()=>{throw new Error('Old request failed');}):reportCopy();
  const old=previewButton(h).onclick();h.el('close-preview').onclick();await previewButton(h).onclick();
  h.el('document-notice').textContent='Keep this notice';pending.resolve();await old;
  assert.equal(h.el('preview-content').textContent,'Saved report');assert.equal(h.el('report-preview').open,true);
  assert.equal(h.el('document-notice').textContent,'Keep this notice');h.noPosts();
 });
 test('report preview loading can be closed with Close or Escape without late reopening',async()=>{
  for(const escape of [false,true]){
   const h=reportHarness(),pending=deferred();h.route=()=>pending.promise;
   const old=previewButton(h).onclick();
   assert.equal(h.el('report-preview').open,true,'Expose a closeable loading dialog.');
   assert.match(h.el('report-preview-status').textContent,/loading/i);
   if(escape)h.el('report-preview').dispatchEvent({type:'cancel'});else h.el('close-preview').onclick();
   pending.resolve(reportCopy());await old;
   assert.equal(h.el('report-preview').open,false);assert.equal(h.el('preview-content').textContent,'');h.noPosts();
  }
 });
 test('report preview refuses a mismatched conversation or version before rendering',async()=>{
  for(const response of [reportCopy(NEW_AID,'Wrong private version'),reportCopy(AID,'Foreign private body',B)]){
   const h=reportHarness();h.route=()=>response;await previewButton(h).onclick();
   assert.equal(h.el('preview-content').textContent,'');assert.equal(h.el('report-preview-meta').textContent,'');
   assert.match(h.el('report-preview-status').textContent,/identity mismatch/i);h.noPosts();
  }
 });
 test('report preview shows its live read error and reopens successfully without sending',async()=>{
  const h=reportHarness();h.route=()=>{throw new Error('Fixture read failure');};await previewButton(h).onclick();
  assert.equal(h.el('report-preview').open,true);assert.match(h.el('report-preview-status').textContent,/Fixture read failure/);
  assert.equal(h.el('preview-content').textContent,'');h.el('close-preview').onclick();
  h.route=()=>reportCopy();await previewButton(h).onclick();assert.equal(h.el('preview-content').textContent,'Saved report');h.noPosts();
 });
 test('report preview clears temporary content and identity when closed or a new chat starts',async()=>{
  const h=reportHarness();h.route=()=>reportCopy();await previewButton(h).onclick();h.el('close-preview').onclick();
  assert.equal(h.el('preview-content').textContent,'');assert.equal(h.el('report-preview-meta').textContent,'');
  await previewButton(h).onclick();h.el('new-chat').onclick();assert.equal(h.el('report-preview').open,false);
  assert.equal(h.el('preview-content').textContent,'');h.noPosts();
 });
 test('oversized unsent drafts survive restore without consent or dispatch', async () => {
  for(const text of ['x'.repeat(12001), '界'.repeat(12001), '🙂'.repeat(6001)]){
   for(const existing of [false,true]){
    const h=harness(),a=conversation(A);h.init(existing?a:null);
    h.run('setReport(true)');h.edit(text);h.el('consent').checked=true;
    h.run('restoreDraft()');
    assert.equal(h.el('prompt').value===text,true,'Restore must retain an oversized editable draft, not silently erase it.');
    assert.equal(h.read('report'),true);
    assert.equal(h.el('consent').checked,false);h.noPosts();
   }
  }
 });
 test('branch selection saves an isolated unsent draft and excludes later history', async () => {
  const h=harness(), a=conversation(A);
  a.active_run_ids=[RID];a.chat_run_ids=[RID];
  a.messages=[{id:'1',role:'user',content:'Original question',run_id:RID},{id:'2',role:'assistant',content:'Original reply',run_id:RID}];
  h.init(a);
  h.route=call=>{assert.equal(call.path,'/api/runs/'+RID);return {id:RID,conversation_id:A,status:'completed',request:{intent:'chat',wire:{prompt:'Original question',intent:'chat',source_ids:[],revision_id:null}}};};
  await h.run(`startBranch('${RID}')`);
  assert.equal(h.el('prompt').value,'Original question');
  assert.equal(h.el('consent').checked,false);
  assert.equal(h.draft(A).branch_from,RID);
  h.run('restoreDraft()');assert.equal(h.read('branchFrom'),RID);
  assert.equal(h.calls.filter(c=>c.method==='POST').length,0);
  h.run("$('leave-branch').onclick()");assert.equal(h.read('branchFrom'),null);
 });
 test('branch send discloses actual prefix before fresh consent and dispatch', async () => {
  const h=harness(), a=conversation(A);a.chat_run_ids=[RID];h.init(a);
  h.run(`setBranch('${RID}')`);h.edit('Regenerate older turn');
  h.route=call=>{if(call.path.endsWith('/preview'))return {confirmation:'f'.repeat(64),model:'fixture',provider:'https://provider.invalid',history:[{role:'user',content:'Old private prefix'}],message:'Regenerate older turn',source_ids:[]};throw new Error('Must not dispatch without reviewed prefix');};
  await h.el('composer').onsubmit({preventDefault(){}});
  assert.equal(h.el('branch-preview').hidden,false);
  assert.match(h.el('branch-history').textContent,/Old private prefix/);
  assert.equal(h.el('consent').checked,false);
  assert.equal(h.calls.filter(c=>c.path.endsWith('/confirmed')).length,0);
  h.edit('Changed draft');assert.equal(h.el('branch-preview').hidden,true);
 });
 test('removed welcome controls do not crash conversation rendering or busy transitions', async () => {
  const h = harness(), a = conversation(A);
  a.messages = [{id: '1', role: 'user', content: 'Existing conversation', run_id: RID}];
  h.init(a); h.removeWelcome();
  assert.equal(h.run("$('weekly')"), null, 'Detached welcome IDs must not be synthesized by the DOM double.');
  assert.equal(h.run("document.querySelectorAll('[data-prompt]').length"), 0);
  assert.doesNotThrow(() => h.run('renderConversation(current)'), 'Opening existing messages removes welcome controls.');
  h.run('busy(true)'); assert.equal(h.el('consent').disabled, true);
  h.run('busy(false)'); assert.equal(h.el('consent').disabled, false);
  h.run('current.archived=true;busy(false)'); assert.equal(h.el('send').disabled, true);
 });
 test('upload delay cannot move or overwrite another conversation draft; shortcuts are guarded', async () => {
  const h = harness(), a = conversation(A), b = conversation(B), file = deferred();
  a.artifacts = [{id: 'f'.repeat(32), run_id: RID, created: 1}];
  h.init(a); h.edit('A private draft');
  h.route = call => {
   if (call.path.endsWith('/sources')) {a.sources = [{id: SID, name: 'a.txt', bytes: 1, sha256: '1'.repeat(64)}]; return {id: SID};}
   if (call.path === '/api/conversations/' + A) return a;
   if (call.path === '/api/conversations/' + B) return b;
   throw new Error(call.path);
  };
  h.el('upload').files = [{size: 1, name: 'a.txt', arrayBuffer: () => file.promise}];
  const uploading = h.run("$('upload').onchange()"); await settle();
  h.run("$('weekly').onclick()"); h.shortcut.onclick(); h.run("$('report-toggle').onclick()");
  const revise = h.el('artifacts').querySelectorAll('button').find(b => b.textContent === 'Revise');
  assert.ok(revise, 'Exercise the real report revision shortcut.'); await revise.onclick();
  assert.deepEqual(h.read('({report,revision})'), {report: false, revision: null}, 'Revise must not change a pending upload draft.');
  assert.equal(h.el('prompt').value, 'A private draft', 'Mutation must guard all prompt shortcuts.');
  await h.run(`openConversation('${B}').catch(()=>{})`);
  const before = h.read('current.id');
  if (before === B) h.edit('B private draft');
  const prompt = h.el('prompt').value;
  file.resolve(new Uint8Array([65]).buffer); await uploading;
  assert.equal(h.read('current.id'), before, 'An upload response must not steal the current view.');
  assert.equal(h.el('prompt').value, prompt);
  assert.equal(h.draft(A).prompt, 'A private draft');
  assert.ok(!h.draft(B)?.sources.includes(SID), 'A source must not enter B draft.');
  await h.run(`openConversation('${B}')`);
  assert.equal(h.draft(A).prompt, 'A private draft', 'Subsequent navigation must not overwrite A.');
 });
 test('archive delay cannot replace the current view or its draft', async () => {
  const h = harness(), a = conversation(A), b = conversation(B), response = deferred();
  h.init(a); h.edit('A original');
  h.route = call => {
   if (call.path.endsWith('/archive')) return response.promise;
   if (call.path === '/api/conversations/' + B) return b;
   if (call.path.startsWith('/api/conversations')) return {items: []};
   throw new Error(call.path);
  };
  const archiving = h.run("$('archive').onclick()"); await settle();
  await h.run(`openConversation('${B}').catch(()=>{})`);
  const before = h.read('current.id'); if (before === B) h.edit('B retained');
  const prompt = h.el('prompt').value;
  response.resolve({...a, archived: true}); await archiving;
  assert.equal(h.read('current.id'), before, 'Archive response must not switch conversations.');
  assert.equal(h.el('prompt').value, prompt);
  assert.equal(h.draft(A).prompt, 'A original');
 });
 for (const change of ['edit', 'new-chat', 'shortcut']) test('create/submit delay preserves confirmed content: ' + change, async () => {
  const h = harness(), response = deferred(), original = 'Reviewed public prompt';
  h.init(null); h.edit(original); h.el('consent').checked = true;
  h.route = call => {
   if (call.path === '/api/conversations' && call.method === 'POST') return response.promise;
   if (call.path === '/api/conversations') return {items: []};
   if (call.path.endsWith('/preview')) return {model:'fixture',provider:'https://provider.invalid',confirmation:'f'.repeat(64)};
   if (call.path.endsWith('/confirmed')) {const e = new Error('Captured send; no provider invoked.'); e.status = 400; throw e;}
   throw new Error(call.path);
  };
  const sending = h.run("$('composer').onsubmit({preventDefault(){}})"); await settle();
  if (change === 'edit') h.edit('Unreviewed private replacement');
  if (change === 'new-chat') h.run("$('new-chat').onclick()");
  if (change === 'shortcut') {h.run("$('weekly').onclick()"); h.shortcut.onclick(); h.run("$('report-toggle').onclick()");}
  response.resolve(conversation(C)); await sending;
  const sends = h.calls.filter(c => c.path.endsWith('/confirmed') && c.method === 'POST');
  assert.ok(sends.length <= 1, 'A create must not admit multiple sends.');
  for (const send of sends) assert.deepEqual(send.body.message, {prompt: original, intent: 'chat', source_ids: [],
   revision_id: null, request_id: send.body.message.request_id, consent: true}, 'Never send replaced or unconfirmed content.');
  if (change !== 'edit') assert.equal(sends.length, 1, 'A guarded shortcut must not lose the confirmed submission.');
 });
 test('definite unaccepted confirmation revokes old consent without losing draft', async () => {
  const h=harness(),a=conversation(A);h.init(a);h.edit('Retained draft');h.el('consent').checked=true;
  h.run("lastSubmission={cid:current.id,body:{prompt:'Retained draft',intent:'chat',source_ids:[],revision_id:null,request_id:'unaccepted-request',consent:true},confirmation:'a'.repeat(64)}");
  h.route=call=>{const e=new Error('Preview expired');e.status=409;e.requestNotAccepted=true;throw e;};
  await h.run('dispatchPending()');
  assert.equal(h.read('lastSubmission'),null);assert.equal(h.el('consent').checked,false);assert.equal(h.el('prompt').value,'Retained draft');
 });
 test('draft edit during preview never sends changed or previously confirmed content', async () => {
  const h=harness(),a=conversation(A),response=deferred();h.init(a);
  h.edit('Confirmed text');h.el('consent').checked=true;
  h.route=call=>{
   if(call.path.endsWith('/preview'))return response.promise;
   if(call.path.endsWith('/confirmed'))throw new Error('Must not send');
   throw new Error(call.path);
  };
  const action=h.run("$('composer').onsubmit({preventDefault(){}})");await settle();
  h.edit('Replacement text');response.resolve({model:'fixture',provider:'https://provider.invalid',confirmation:'a'.repeat(64)});await action;
  assert.equal(h.calls.filter(c=>c.path.endsWith('/confirmed')).length,0);
  assert.equal(h.el('prompt').value,'Replacement text');assert.equal(h.el('consent').checked,false);
 });
 test('same model endpoint profile change cannot reuse browser consent', async () => {
  const h=harness(),a=conversation(A);h.init(a);h.el('model-choice').value='first';
  h.edit('Reviewed draft');h.el('consent').checked=true;
  h.route=call=>{
   if(call.path.endsWith('/preview'))return {profile:'second',model:'fixture',provider:'https://provider.invalid',confirmation:'a'.repeat(64)};
   if(call.path==='/api/models')return {selected:'second',items:[{profile:'second',model:'fixture',provider:'https://provider.invalid'}]};
   if(call.path.endsWith('/confirmed')){const e=new Error('Unexpected send');e.status=400;throw e;}
   throw new Error(call.path);
  };
  await h.run("$('composer').onsubmit({preventDefault(){}})");
  assert.equal(h.calls.filter(c=>c.path.endsWith('/confirmed')).length,0);
  assert.equal(h.el('consent').checked,false);assert.equal(h.el('prompt').value,'Reviewed draft');
 });
 test('completed run keeps navigation locked until its conversation refresh finishes', async () => {
  const h = harness(), a = conversation(A), b = conversation(B), response = deferred();
  h.init(a); h.edit('A retained draft');
  h.route = call => {
   if (call.path === '/api/runs/' + RID) return {id: RID, conversation_id: A, status: 'completed', preview: '', request: {intent: 'chat'}};
   if (call.path === '/api/conversations/' + A) return response.promise;
   if (call.path === '/api/conversations/' + B) return b;
   if (call.path === '/api/conversations') return {items: [a, b]};
   throw new Error(call.path);
  };
  h.run(`watch('${RID}')`); await settle();
  await h.run(`openConversation('${B}').catch(()=>{})`);
  assert.equal(h.read('current.id'), A, 'Do not release the run lock before the final refresh returns.');
  response.resolve(a); await settle();
  assert.equal(h.read('activeRun'), null); assert.equal(h.el('prompt').value, 'A retained draft');
  await h.run(`openConversation('${B}')`); assert.equal(h.read('current.id'), B);
 });
 test('completed list refresh failure never restarts a poll over another conversation draft', async () => {
  const h=harness(),a=conversation(A),b=conversation(B);h.init(a);
  const receipt={id:RID,conversation_id:A,status:'completed',preview:'',request:{intent:'chat',prompt:'Finished question'}};
  let listReads=0;
  h.route=call=>{
   if(call.path==='/api/runs/'+RID)return receipt;
   if(call.path==='/api/conversations/'+A)return a;
   if(call.path==='/api/conversations/'+B)return b;
   if(call.path==='/api/conversations'){if(++listReads===1)throw new Error('Injected list refresh failure');return {items:[a,b]};}
   throw new Error(call.path);
  };
  h.run(`watch('${RID}')`);await settle();
  assert.equal(h.read('activeRun'),null);
  await h.run(`openConversation('${B}')`);h.edit('Only for conversation B');
  h.tick();await settle();
  assert.equal(h.read('current.id'),B,'A finished run must never navigate away from the current draft.');
  assert.equal(h.el('prompt').value,'Only for conversation B');
  assert.equal(h.calls.filter(call=>call.path==='/api/runs/'+RID).length,1,'A failed list refresh is not an unknown run.');
 });
 test('delayed older poll cannot replace a newer conversation run or clear its receipt', async () => {
  const h=harness(),a=conversation(A),b=conversation(B),old=deferred(),next='f'.repeat(32);h.init(a);
  const completed={id:RID,conversation_id:A,status:'completed',preview:'',request:{intent:'chat',prompt:'Finished A'}};
  let reads=0;
  h.route=call=>{
   if(call.path==='/api/runs/'+RID)return ++reads===1?old.promise:completed;
   if(call.path==='/api/runs/'+next)return {id:next,conversation_id:B,status:'running',preview:'',request:{intent:'chat',prompt:'Pending B'}};
   if(call.path==='/api/conversations/'+A)return a;
   if(call.path==='/api/conversations/'+B)return b;
   if(call.path==='/api/conversations')return {items:[a,b]};
   throw new Error(call.path);
  };
  h.run(`watch('${RID}')`);await settle();h.run(`watch('${RID}')`);await settle();
  await h.run(`openConversation('${B}')`);h.edit('B retained draft');
  h.run(`lastSubmission={cid:'${B}',body:{prompt:'Pending B',request_id:'pending-b'}};sessionStorage.setItem(receiptKey,JSON.stringify(lastSubmission));watch('${next}')`);await settle();
  old.resolve(completed);await settle();
  assert.equal(h.read('current.id'),B);assert.equal(h.read('activeRun'),next);
  assert.equal(h.read('lastSubmission.body.request_id'),'pending-b');
  assert.equal(JSON.parse(h.storage.get(pendingKey)).body.request_id,'pending-b');
  assert.equal(h.el('prompt').value,'B retained draft');
 });
 test('partially failed upload makes every retained selection visible and removable', async () => {
  const h=harness(),a=conversation(A);h.init(a);h.edit('Retain my upload draft');
  const source={id:SID,name:'first.txt',bytes:1,sha256:'1'.repeat(64)};
  h.route=call=>{
   if(call.path.endsWith('/sources')){a.sources=[source];return source;}
   if(call.path==='/api/conversations/'+A)return a;
   throw new Error(call.path);
  };
  h.el('upload').files=[{name:'first.txt',size:1,arrayBuffer:async()=>new Uint8Array([65]).buffer},{name:'too-large.txt',size:12*1024+1}];
  await h.run("$('upload').onchange()");
  const controls=h.el('sources').querySelectorAll('input');
  assert.equal(controls.length,1,'A successful partial upload must be visible even when a later file fails.');
  assert.equal(controls[0].checked,true);assert.match(h.el('sources').textContent,/first\.txt/);
  controls[0].checked=false;controls[0].onchange();assert.deepEqual(h.read('[...selected]'),[]);
  assert.equal(h.el('prompt').value,'Retain my upload draft');
  assert.match(h.el('document-notice').textContent,/12 KiB/);
 });
 test('upload readback failure never selects invisible newly saved material', async () => {
  const h=harness(),a=conversation(A);h.init(a);h.edit('Retained after readback failure');
  h.route=call=>{
   if(call.path.endsWith('/sources'))return {id:SID,name:'saved.txt',bytes:1,sha256:'1'.repeat(64)};
   if(call.path==='/api/conversations/'+A)throw new Error('Injected readback failure');
   throw new Error(call.path);
  };
  h.el('upload').files=[{name:'saved.txt',size:1,arrayBuffer:async()=>new Uint8Array([65]).buffer}];
  await h.run("$('upload').onchange()");
  assert.deepEqual(h.read('[...selected]'),[],'No new material may be selected without visible readback.');
  assert.equal(h.el('prompt').value,'Retained after readback failure');
  assert.match(h.el('notice').textContent,/saved.*refresh failed/i);
 });
 const saved = {cid: A, body: {prompt: 'Legacy reviewed', intent: 'chat', source_ids: [SID], revision_id: null,
  request_id: 'legacy-request-001', consent: true}};
 const wire = {prompt: saved.body.prompt, intent: 'chat', source_ids: [SID], revision_id: null};
 function legacyHarness(kind = 'match') {
  const h = harness(), a = conversation(A);
  a.runs = kind === 'missing' ? [] : [{id: RID, status: 'running'}];
  const status = {id: RID, conversation_id: kind === 'cid' ? B : A,
   request_id: kind === 'request-id' ? 'another-request' : saved.body.request_id,
   status: 'running', preview: '', request: {wire: {...wire, prompt: kind === 'wire' ? 'Different content' : wire.prompt}}};
  h.storage.set(legacyKey, JSON.stringify(saved)); h.storage.set('unrelated-tab-record', 'keep');
  h.route = call => {
   if(call.path === '/api/models') return {selected:'fixture',items:[{profile:'fixture',model:'fixture',provider:'https://provider.invalid'}]};
   if (call.path === '/api/bootstrap') return {csrf: 'fixture-csrf', workspace_id: workspace,
    database_version: 3, model: 'fixture', provider: 'https://provider.invalid'};
   if (call.path === '/api/conversations') return {items: [a]};
   if (call.path === '/api/conversations/' + A) return a;
   if (call.path === '/api/runs/' + RID) return status;
   throw new Error(call.path);
  };
  return h;
 }
 const recovery = h => h.el('notice').querySelectorAll('button').find(b => /(?:check|recover).*receipt/i.test(b.textContent));
 test('legacy bootstrap explicitly blocks sending, does not POST or auto-migrate', async () => {
  const h = legacyHarness(); await h.run('boot()');
  assert.equal(h.el('send').disabled, true, 'Unbound v1 pending must block sending.');
  assert.match(h.el('notice').textContent, /(?:older|old|legacy|unbound)/i);
  assert.ok(recovery(h), 'Expose a user-invoked verifiable receipt check.');
  h.edit('Another private draft'); h.el('consent').checked = true;
  await h.run("$('composer').onsubmit({preventDefault(){}})");
  h.noPosts(); assert.ok(h.storage.has(legacyKey)); assert.ok(!h.storage.has(pendingKey));
 });
 test('legacy explicit receipt check matches ID/cid/wire, migrates only then, watches with GET', async () => {
  const h = legacyHarness(); await h.run('boot()');
  const button = recovery(h); assert.ok(button, 'Receipt recovery entry point is missing.');
  await button.onclick(); await settle(); h.noPosts();
  assert.ok(h.calls.some(c => c.path === '/api/conversations/' + A));
  assert.ok(h.calls.filter(c => c.path === '/api/runs/' + RID).length >= 2, 'Verify receipt then watch its status.');
  assert.deepEqual(JSON.parse(h.storage.get(pendingKey)), saved);
  assert.ok(!h.storage.has(legacyKey)); assert.equal(h.read('activeRun'), RID);
 });
 for (const kind of ['missing', 'request-id', 'cid', 'wire']) test('legacy ' + kind + ' mismatch stays blocked; discard is confirmed and tab-only', async () => {
  const h = legacyHarness(kind); await h.run('boot()');
  const button = recovery(h); assert.ok(button, 'Receipt recovery entry point is missing.');
  await button.onclick(); await settle(); h.noPosts();
  assert.equal(h.el('send').disabled, true); assert.ok(h.storage.has(legacyKey)); assert.ok(!h.storage.has(pendingKey));
  const discard = h.el('notice').querySelectorAll('button').find(b => /discard|abandon/i.test(b.textContent));
  assert.ok(discard, 'Provide an explicit confirmed discard for an unverifiable record.');
  h.confirm(false); await discard.onclick(); assert.ok(h.storage.has(legacyKey));
  h.confirm(true); await discard.onclick(); assert.ok(!h.storage.has(legacyKey));
  assert.equal(h.confirmations(), 2); assert.equal(h.storage.get('unrelated-tab-record'), 'keep'); h.noPosts();
 });
 const filter = process.env.OFFICE_RACE_FILTER || '';
 const selectedTests = tests.filter(({name}) => name.includes(filter));
 assert.ok(selectedTests.length, 'OFFICE_RACE_FILTER must select at least one test.');
 let failed = 0;
 for (const {name, action} of selectedTests) {
  try {await action(); console.log('PASS ' + name);}
  catch (error) {failed++; console.error('FAIL ' + name + '\n' + error.stack);}
 }
 console.log(JSON.stringify({tests: selectedTests.length, passed: selectedTests.length - failed, failed, filter}));
 if (failed) process.exitCode = 1;
}

async function remainingAcceptance(page, cli, workspace, fixtureRoot) {
 const {execFile} = require('node:child_process');
 const {promisify} = require('node:util');
 const runCLI = promisify(execFile);
 const waitFor = async (check, message) => {
  const deadline = Date.now() + 12000;
  while (Date.now() < deadline) {if (await check()) return; await new Promise(r => setTimeout(r, 80));}
  throw new Error(message);
 };
 const pressTo = async selector => {
  for (let n = 0; n < 20; n++) {
   if (await page.locator(selector).evaluate(el => el === document.activeElement)) return;
   await page.keyboard.press('Tab');
  }
  throw new Error('Keyboard could not reach ' + selector);
 };
 const long = cli(['conversations', 'list']).items.find(c => c.title === 'Long conversation fixture');
 assert.ok(long);
 await page.locator('#conversations button', {hasText: long.title}).click();
 await page.locator('.message').last().waitFor();
 assert.equal(await page.locator('.message').count(), 400);
 assert.ok(await page.locator('#messages').evaluate(el => el.scrollHeight > el.clientHeight * 10));
 await page.locator('#prompt').focus();
 await page.keyboard.type('Unsent long chat draft');
 await page.keyboard.press('Shift+Enter');
 await page.keyboard.type('Second paragraph');
 const draft = 'Unsent long chat draft\nSecond paragraph';
 assert.equal(await page.locator('#prompt').inputValue(), draft);
 assert.equal(await page.locator('#consent').isChecked(), false, 'Typing a multiline draft must never imply consent.');
 assert.equal(cli(['conversations', 'show', '--conversation', long.id]).messages.length, 400, 'Typing a draft must not append a sent turn.');
 await page.locator('#search').focus();
 await page.keyboard.type('Saved question 003');
 const hit = page.locator('#search-results button').first();
 await hit.waitFor();
 await pressTo('#show-archived'); await pressTo('#search-results button');
 await page.keyboard.press('Enter');
 await page.waitForFunction(() => document.activeElement?.classList.contains('search-hit'));
 const message = page.locator('.search-hit');
 assert.match(await message.innerText(), /Saved question 003/);
 assert.ok(await message.evaluate(el => {const r=el.getBoundingClientRect(), p=el.closest('#messages').getBoundingClientRect();return r.bottom>p.top && r.top<p.bottom;}));
 assert.equal(await page.locator('#prompt').inputValue(), draft);
 await page.reload(); await page.locator('.message').last().waitFor();
 assert.equal(await page.locator('#prompt').inputValue(), draft);
 // Native tab order and focused button activation remain supported.
 await page.locator('#new-chat').focus(); await page.keyboard.press('Enter');
 await page.locator('#prompt').focus();
 await page.keyboard.press('Tab');
 assert.equal(await page.locator('#upload').evaluate(el=>el===document.activeElement),true);
 await page.keyboard.press('Tab');
 assert.equal(await page.locator('#report-toggle').evaluate(el=>el===document.activeElement),true);
 await page.keyboard.press('Tab');
 assert.equal(await page.locator('#writing-open').evaluate(el=>el===document.activeElement),true);
 await page.keyboard.press('Tab');
 assert.equal(await page.locator('#preview-request').evaluate(el=>el===document.activeElement),true);
 await page.keyboard.press('Shift+Tab');
 assert.equal(await page.locator('#writing-open').evaluate(el=>el===document.activeElement),true);
 await page.keyboard.press('Shift+Tab');
 assert.equal(await page.locator('#report-toggle').evaluate(el=>el===document.activeElement),true);
 await page.keyboard.press('Shift+Tab');
 assert.equal(await page.locator('#upload').evaluate(el=>el===document.activeElement),true);
 assert.notEqual(await page.locator('.file-button').evaluate(el=>getComputedStyle(el).outlineStyle),'none', 'Keyboard material picker needs a visible focus indicator on its label.');
 await page.locator('#prompt').fill('hold-browser');
 await pressTo('#consent'); await page.keyboard.press('Space');
 await pressTo('#send'); await page.keyboard.press('Enter');
 await page.locator('#stop').waitFor();
 await waitFor(async () => fs.access(path.join(fixtureRoot, 'hold-browser.started')).then(()=>true,()=>false), 'Provider never received browser request');
 const created = cli(['conversations', 'list']).items.find(c => c.title === 'New conversation');
 const browserRun = cli(['conversations', 'show', '--conversation', created.id]).runs[0];
 assert.equal(cli(['runs', 'stop', '--run', browserRun.id]).status, 'stopping');
 await page.waitForFunction(() => document.getElementById('pending').textContent.includes('Stopping'));
 assert.equal(await page.locator('#send').isDisabled(), true);
 const blockedConversation=cli(['conversations','create','--title','Blocked other conversation']);
 const busyAttempt=await page.evaluate(async cid=>{
  const bootstrap=await (await fetch('/api/bootstrap')).json();
  const response=await fetch('/api/conversations/'+cid+'/runs',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':bootstrap.csrf},body:JSON.stringify({prompt:'Do not admit while stopping',intent:'chat',source_ids:[],revision_id:null,request_id:'blocked-while-stopping',consent:true})});
  return response.status;
 },blockedConversation.id);
 assert.equal(busyAttempt,409, 'Stopping must retain the workspace execution slot across conversations.');
 assert.deepEqual(cli(['conversations','show','--conversation',blockedConversation.id]).runs,[]);
 await fs.writeFile(path.join(fixtureRoot, 'hold-browser.release'), 'release');
 await waitFor(() => cli(['runs', 'show', '--run', browserRun.id]).status === 'cancelled', 'Browser request did not cancel');
 await page.waitForFunction(() => !document.getElementById('prompt').disabled);
 assert.match(await page.locator('#notice').innerText(), /Stopped by the user/);
 assert.equal(cli(['conversations', 'show', '--conversation', created.id]).messages.length, 0);
 // Other direction: real CLI submits, browser observes and stops the same receipt.
 const args = ['chat', '--conversation', created.id, '--prompt', 'hold-cli', '--request-id', 'remaining-cli-stop'];
 const preview = cli(args);
 const child = runCLI(python, ['-m','pocketchat','office','--data-dir',workspace,'--json',...args,'--confirm',preview.confirmation], {cwd:root,encoding:'utf8',timeout:20000}).then(
  r => ({code:0,...r}), e => ({code:e.code,stdout:e.stdout,stderr:e.stderr}));
 await waitFor(async () => fs.access(path.join(fixtureRoot, 'hold-cli.started')).then(()=>true,()=>false), 'Provider never received CLI request');
 await page.locator('#conversations button', {hasText: 'New conversation'}).click();
 await page.locator('#stop').waitFor();
 const cliRun = cli(['conversations','show','--conversation',created.id]).runs[0];
 await page.locator('#stop').focus(); await page.keyboard.press('Enter');
 await waitFor(() => cli(['runs','show','--run',cliRun.id]).status === 'stopping', 'CLI did not observe browser stop');
 await page.waitForFunction(() => document.getElementById('pending').textContent.includes('Stopping'));
 await fs.writeFile(path.join(fixtureRoot,'hold-cli.release'), 'release');
 const terminal = await child;
 assert.equal(terminal.code, 1, terminal.stderr);
 const receipt = JSON.parse(terminal.stdout).result;
 assert.equal(receipt.id, cliRun.id); assert.equal(receipt.status, 'cancelled');
 await page.waitForFunction(() => !document.getElementById('prompt').disabled);
 assert.match(await page.locator('#notice').innerText(), /Stopped by the user/);
 assert.equal(cli(['conversations','show','--conversation',created.id]).messages.length, 0);
 // A retry is explicit and requires new consent; it does not auto-dispatch.
 await page.locator('#notice button').focus(); await page.keyboard.press('Enter');
 assert.equal(await page.locator('#prompt').inputValue(), 'hold-cli');
 assert.equal(await page.locator('#consent').isChecked(), false);
 await page.locator('#new-chat').focus(); await page.keyboard.press('Enter');
 await page.locator('#search').fill('');
 await page.locator('#conversations button', {hasText: long.title}).click();
 await page.waitForFunction(title => document.getElementById('rename').textContent === title && !document.getElementById('prompt').disabled, long.title);
 assert.equal(await page.locator('#prompt').inputValue(), draft);
 await page.screenshot({path:path.join(output,'p1-remaining-desktop.png')});
 return {long_conversation_messages:400, keyboard_search_location:true, multiline_draft_reload:true, keyboard_send_stop_retry:true, keyboard_material_focus:true, stopping_retains_slot:true,
  browser_request_cli_stop:true, cli_request_browser_stop:true, cancelled_output_not_saved:true, isolated_draft_retained:true};
}

async function materialsPanel(page, visible) {
 const open=await page.locator('#materials-panel').evaluate(e=>e.open);
 if(open!==visible)await page.locator(visible?'#materials-toggle':'#close-materials').click();
}
async function searchEntry(page) {
 if(!await page.locator('#search').isVisible())await page.locator('#search-toggle').click();
}

async function reportDocumentAcceptance(page,cli,send) {
 const {createHash}=require('node:crypto');
 const c=cli(['conversations','create','--title','Report structure and predecessor changes']);
 const sourceFile=path.join(output,'document-material.txt');await fs.writeFile(sourceFile,'Twelve customer follow-ups are complete. Prepare the handover and confirm a review date.');
 const material=cli(['materials','add','--conversation',c.id,'--file',sourceFile]);
 send(['report','create','--conversation',c.id,'--prompt','Create a report.','--source',material.id,'--request-id','document-first']);
 const old=cli(['conversations','show','--conversation',c.id]).artifacts[0];
 send(['report','revise','--conversation',c.id,'--version',old.id,'--prompt','Shorten it.','--source',material.id,'--request-id','document-revision']);
 const latest=cli(['conversations','show','--conversation',c.id]).artifacts[0];
 const checks=[],failures=[],models=[];
 const result={mode:'report-document',checks,failures,versions:[old.id,latest.id],models};
 const save=()=>fs.writeFile(path.join(output,'report-document-result.json'),JSON.stringify(result,null,2));
 const button=page.locator('#report-document-open'),region=page.locator('#report-document');
 const card=index=>page.locator('.artifact').nth(index).getByRole('button',{name:'Preview',exact:true});
 const close=async()=>{
  if(await page.locator('#report-preview').evaluate(e=>e.open))await page.locator('#close-preview').click();
  await page.locator('#report-preview').waitFor({state:'hidden'});
 };
 const open=async index=>{
  await close();await materialsPanel(page,false);
  if(await page.locator('#rename').textContent()!==c.title){
   if(!await page.locator('#conversations').isVisible())await page.locator('#sidebar-toggle').click();
   await page.locator('#conversations').getByRole('button',{name:c.title,exact:true}).click();
   await page.waitForFunction(title=>document.getElementById('rename').textContent===title,c.title);
  }
  await materialsPanel(page,true);await card(index).click();
  await page.waitForFunction(()=>document.getElementById('preview-content').textContent.length>0);
 };
 const inspect=async()=>{
  const response=page.waitForResponse(r=>r.url().endsWith('/document'));
  await button.click();const r=await response;assert.equal(r.status(),200);
  const model=await r.json();await page.waitForFunction(()=>!document.getElementById('report-document').hidden);
  return model;
 };
 const check=async(name,action)=>{
  try{await action();checks.push(name);}catch(error){failures.push({name,error:error.message,stack:error.stack});await page.screenshot({path:path.join(output,'report-document-failure-'+failures.length+'.png')});}
  finally{await close();await page.setViewportSize({width:1440,height:1000});await page.unroute('**/api/conversations/*/artifacts/*/document');await page.unroute('**/api/conversations/*/artifacts/*/view');}
 };
 await page.reload();await open(0);await save();
 assert.equal(await button.count(),1,'The saved preview needs its Structure & changes button.');
 await close();
 await check('explicit lazy inspection equals CLI for both immutable versions',async()=>{
  let reads=0;const listener=request=>{if(request.url().endsWith('/document'))reads++;};page.on('request',listener);
  try{
   for(const [index,version] of [[1,old],[0,latest]]){
    const before=reads;await open(index);assert.equal(reads,before,'Preview body must not fetch structure automatically.');
    const body=await page.locator('#preview-content').textContent(),model=await inspect();
    const expected=cli(['report','inspect','--conversation',c.id,'--version',version.id]);assert.deepEqual(model,expected);models.push(model);
    assert.equal(await region.locator('.report-current .report-block-text').allTextContents().then(x=>x.join('')),model.blocks.map(b=>b.text).join(''));
    assert.equal(await page.locator('#preview-content').textContent(),body);
    const text=await region.textContent();for(const value of [model.version_id,model.content_sha256,...model.blocks.map(b=>b.id)])assert.ok(text.includes(value),value);
    if(model.predecessor)assert.ok(text.includes(model.predecessor));else assert.match(text,/first version|no predecessor/i);
    const md=await page.request.get(new URL('/api/conversations/'+c.id+'/artifacts/'+version.id+'/md',page.url()).href);assert.equal(md.status(),200);
    const mdText=await md.text(),cliFile=path.join(output,'document-'+version.id+'.md');
    cli(['export','--conversation',c.id,'--version',version.id,'--format','md','--out',cliFile]);
    assert.equal(mdText,await fs.readFile(cliFile,'utf8'));assert.ok(mdText.endsWith(model.blocks.map(b=>b.text).join('')));await close();
   }
   assert.equal(reads,2);
  }finally{page.off('request',listener);}
 });
 await check('keyboard activation focus return and draft consent selection isolation',async()=>{
  await materialsPanel(page,true);await page.locator('#sources input').check();
  await materialsPanel(page,false);await page.locator('#prompt').fill('Retain the unsent document question');await page.locator('#consent').check();
  const draft=await page.evaluate(()=>Object.fromEntries(Object.entries(sessionStorage).filter(([k])=>k.includes('draft'))));
  await materialsPanel(page,true);await card(0).focus();await page.keyboard.press('Enter');await button.waitFor({state:'visible'});
  await button.focus();await page.keyboard.press('Enter');await region.waitFor({state:'visible'});
  assert.equal(await button.evaluate(e=>document.activeElement===e),true,'Reading must preserve keyboard focus.');
  await page.keyboard.press('Escape');assert.equal(await card(0).evaluate(e=>document.activeElement===e),true);
  assert.equal(await page.locator('#prompt').inputValue(),'Retain the unsent document question');assert.equal(await page.locator('#consent').isChecked(),true);
  assert.equal(await page.locator('#sources input').isChecked(),true);
  assert.deepEqual(await page.evaluate(()=>Object.fromEntries(Object.entries(sessionStorage).filter(([k])=>k.includes('draft')))),draft);
 });
 await check('content-free read failure and identity refusal retry with same button',async()=>{
  await open(0);const body=await page.locator('#preview-content').textContent();
  for(const malformed of [false,true]){
   await page.route('**/api/conversations/*/artifacts/*/document',route=>route.fulfill({status:malformed?200:503,contentType:'application/json',body:JSON.stringify(malformed?{...models[1],conversation_id:'f'.repeat(32),blocks:[{text:'Private response body'}]}:{error:'Private response body'})}),{times:1});
   await button.click();await page.waitForFunction(()=>/unavailable|could not|mismatch|invalid/i.test(document.getElementById('report-document-status').textContent));
   assert.equal(await region.textContent(),'');assert.doesNotMatch(await page.locator('#report-document-status').textContent(),/Private response body/);
   assert.equal(await page.locator('#preview-content').textContent(),body);assert.equal(await button.isEnabled(),true);
  }
  assert.deepEqual(await inspect(),models[1]);
 });
 await check('equal text with conservative changed IDs explains no changes',async()=>{
  await open(0);const model=JSON.parse(JSON.stringify(models[1]));
  model.comparison.changes=[{kind:'equal',before:model.blocks.map((block,index)=>({...block,id:'ambiguous-before-'+index})),after:model.blocks}];
  await page.route('**/api/conversations/*/artifacts/*/document',route=>route.fulfill({contentType:'application/json',body:JSON.stringify(model)}),{times:1});
  await inspect();assert.match(await region.textContent(),/No text changes/);assert.match(await region.textContent(),/Unchanged/);
 });
 await check('late compare success and error cannot reopen or replace a newer preview',async()=>{
  for(const fails of [false,true]){
   await open(1);let release,reached;const gate=new Promise(r=>release=r),started=new Promise(r=>reached=r);
   const routeHandler=async route=>{const response=fails?null:await route.fetch();reached();await gate;
    if(fails)await route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'Private stale error'})});else await route.fulfill({response});};
   await page.route('**/api/conversations/*/artifacts/*/document',routeHandler,{times:1});
   await button.click();await started;assert.match(await page.locator('#report-document-status').textContent(),/loading/i);
   await page.keyboard.press('Escape');assert.equal(await region.textContent(),'');
   await open(0);await inspect();const saved=await region.textContent();release();await page.waitForLoadState('networkidle');
   assert.equal(await region.textContent(),saved);assert.doesNotMatch(await page.locator('#report-document-status').textContent(),/Private stale/);await close();
  }
 });
 await check('long literal structure remains inert and readable at 320 and 390 pixels',async()=>{
  const text='# Planning review 🙂\n\n'+('The handover has an owner, a due date, and a review checkpoint. '.repeat(20))+'\n\n'+
   '<script>window.documentPwned=1</script><img src=x onerror="window.documentPwned=1"> [link](javascript:alert(1))\n'+
   'https://fixture.invalid/'+('report-version-identity-'.repeat(30))+'\n';
  const synthetic={...models[1],content_sha256:createHash('sha256').update(text).digest('hex'),blocks:[{id:'b_'+('a'.repeat(64)),kind:'paragraph',start:0,end:[...text].length,text}],comparison:{base_version_id:old.id,changes:[{kind:'replace',before:models[0].blocks,after:[]}]}};
  synthetic.comparison.changes[0].after=synthetic.blocks;
  await page.route('**/api/conversations/*/artifacts/*/view',route=>route.fulfill({contentType:'application/json',body:JSON.stringify({id:latest.id,cid:c.id,predecessor:old.id,content:text,sources:synthetic.sources})}),{times:1});
  await page.route('**/api/conversations/*/artifacts/*/document',route=>route.fulfill({contentType:'application/json',body:JSON.stringify(synthetic)}),{times:1});
  await open(0);await inspect();assert.equal(await region.locator('.report-current .report-block-text').textContent(),text);
  assert.equal(await region.locator('script,img,a').count(),0);assert.equal(await page.evaluate(()=>window.documentPwned),undefined);
  for(const width of [320,390]){
   await page.setViewportSize({width,height:844});const box=await page.locator('#report-preview').boundingBox();
   assert.ok(box.x>=0 && box.x+box.width<=width,JSON.stringify({width,box}));
   const metrics=await region.evaluate(e=>({page:document.documentElement.scrollWidth,viewport:innerWidth,region:e.scrollWidth,client:e.clientWidth}));
   await fs.writeFile(path.join(output,'report-document-'+width+'-metrics.json'),JSON.stringify({box,...metrics},null,2));
   assert.ok(metrics.page<=metrics.viewport,'Page must fit: '+JSON.stringify(metrics));
   assert.ok(metrics.region<=metrics.client,'Structure must fit: '+JSON.stringify(metrics));
   await region.scrollIntoViewIfNeeded();await page.screenshot({path:path.join(output,'report-document-'+width+'.png')});
   await page.locator('#report-preview').evaluate(e=>e.scrollTop=e.scrollHeight);await page.screenshot({path:path.join(output,'report-document-'+width+'-end.png')});
   await page.keyboard.press('Tab');assert.equal(await page.evaluate(()=>document.getElementById('report-preview').contains(document.activeElement)),true,'Keyboard focus must stay inside the native preview dialog.');
  }
  await page.setViewportSize({width:1440,height:1000});
 });
 await check('archived reload reconstructs the same exact structure without a send',async()=>{
  await close();await materialsPanel(page,false);cli(['conversations','archive','--conversation',c.id]);await page.locator('#show-archived').check();await page.reload();
  await open(0);assert.deepEqual(await inspect(),models[1]);assert.equal(await page.locator('#prompt').inputValue(),'Retain the unsent document question');
  assert.equal(await page.locator('#report-document-open').isEnabled(),true);
 });
 await save();assert.deepEqual(failures,[],'Report document Chrome checks failed.');return result;
}

async function reportPreviewAcceptance(page,cli,send) {
 const c=cli(['conversations','create','--title','Report preview isolation']);
 send(['report','create','--conversation',c.id,'--prompt','Create a report.','--request-id','preview-first']);
 const old=cli(['conversations','show','--conversation',c.id]).artifacts[0];
 send(['report','revise','--conversation',c.id,'--version',old.id,'--prompt','Shorten it.','--request-id','preview-revision']);
 const latest=cli(['conversations','show','--conversation',c.id]).artifacts[0];
 const foreign=cli(['conversations','create','--title','Other preview conversation']);
 const checks=[],failures=[];
 const close=async()=>{if(await page.locator('#report-preview').evaluate(e=>e.open))await page.locator('#close-preview').click();};
 const open=async()=>{
  await close();await materialsPanel(page,false);
  await page.locator('#conversations').getByRole('button',{name:c.title,exact:true}).click();
  await page.waitForFunction(title=>document.getElementById('rename').textContent===title,c.title);
  await materialsPanel(page,true);
 };
 const card=index=>page.locator('.artifact').nth(index).getByRole('button',{name:'Preview',exact:true});
 const check=async(name,action)=>{
  try{await action();checks.push(name);}catch(error){failures.push({name,error:error.message});}
  finally{await close();}
 };
 const delayed=async(fails=false)=>{
  let release,reached;const gate=new Promise(r=>release=r),started=new Promise(r=>reached=r);
  await page.route('**/api/conversations/*/artifacts/*/view',async route=>{
   const response=fails?null:await route.fetch();reached();await gate;
   if(fails)await route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'Old preview read failed'})});
   else await route.fulfill({response});
  },{times:1});
  return {started,release};
 };
 await page.reload();await open();
 await check('historical exact version, keyboard return and draft isolation',async()=>{
  await materialsPanel(page,false);await page.locator('#prompt').fill('Retain this unsent preview question');await page.locator('#consent').check();
  await materialsPanel(page,true);await card(1).focus();await page.keyboard.press('Enter');
  await page.waitForFunction(()=>document.getElementById('preview-content').textContent.includes('Risks'));
  assert.ok((await page.evaluate(()=>document.getElementById('report-preview-meta')?.textContent || '')).includes(old.id));
  await page.keyboard.press('Escape');assert.equal(await card(1).evaluate(e=>document.activeElement===e),true);
  assert.equal(await page.locator('#preview-content').textContent(),'');
  assert.equal(await page.locator('#prompt').inputValue(),'Retain this unsent preview question');
  assert.equal(await page.locator('#consent').isChecked(),true);
 });
 await check('phone report preview stays inside 320 and 390 pixel viewports',async()=>{
  await card(0).click();await page.waitForFunction(()=>document.getElementById('preview-content').textContent.length>0);
  for(const width of [320,390]){
   await page.setViewportSize({width,height:844});
   const box=await page.locator('#report-preview').boundingBox();
   assert.ok(box.x>=0 && box.x+box.width<=width,'Report dialog must fit the viewport: '+JSON.stringify({width,box}));
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   await page.screenshot({path:path.join(output,'report-preview-'+width+'.png')});
  }
 });
 await page.setViewportSize({width:1440,height:1000});
 await check('close during loading and newer version reject an older success',async()=>{
  const held=await delayed();
  try{
   await card(1).click();await held.started;
   const loading=await page.locator('#report-preview').evaluate(e=>e.open);
   if(loading)await page.keyboard.press('Escape');
   await card(0).click();await page.waitForFunction(()=>document.getElementById('preview-content').textContent.length>0);
   held.release();await page.waitForLoadState('networkidle');
   assert.equal(loading,true,'Loading must be visible and closeable.');
   assert.ok((await page.evaluate(()=>document.getElementById('report-preview-meta')?.textContent || '')).includes(latest.id));
   assert.doesNotMatch(await page.locator('#preview-content').textContent(),/Risks/);
  }finally{held.release();}
 });
 await check('late failure after close and conversation switch stays discarded',async()=>{
  const held=await delayed(true);
  try{
   await card(1).click();await held.started;await close();await materialsPanel(page,false);
   await page.locator('#conversations').getByRole('button',{name:foreign.title,exact:true}).click();
   await page.waitForFunction(title=>document.getElementById('rename').textContent===title,foreign.title);
   held.release();await page.waitForLoadState('networkidle');
   assert.equal(await page.locator('#report-preview').evaluate(e=>e.open),false);
   assert.equal(await page.locator('#preview-content').textContent(),'');
   assert.equal(await page.locator('#document-notice').textContent(),'');
  }finally{held.release();}
 });
 await open();
 await check('mismatched identity refuses content and explicit reopen recovers',async()=>{
  await page.route('**/api/conversations/*/artifacts/*/view',route=>route.fulfill({contentType:'application/json',body:JSON.stringify({id:old.id,cid:foreign.id,content:'Foreign fixture body',sources:[]})}),{times:1});
  await card(1).click();
  await page.waitForFunction(()=>/identity mismatch/i.test(document.getElementById('report-preview-status')?.textContent || ''));
  assert.equal(await page.locator('#preview-content').textContent(),'');
  assert.match(await page.evaluate(()=>document.getElementById('report-preview-status')?.textContent || ''),/identity mismatch/i);
  await close();await card(1).click();await page.waitForFunction(()=>document.getElementById('preview-content').textContent.includes('Risks'));
  assert.ok((await page.evaluate(()=>document.getElementById('report-preview-meta')?.textContent || '')).includes(old.id));
 });
 await check('reload restores the draft and exact saved preview without replay',async()=>{
  await page.reload();await open();
  assert.equal(await page.locator('#prompt').inputValue(),'Retain this unsent preview question');
  assert.equal(await page.locator('#consent').isChecked(),false);
  await card(0).click();await page.waitForFunction(()=>document.getElementById('preview-content').textContent.length>0);
  assert.ok((await page.evaluate(()=>document.getElementById('report-preview-meta')?.textContent || '')).includes(latest.id));
  assert.equal(cli(['conversations','show','--conversation',c.id]).runs.length,2);
 });
 const result={checks,failures,browser_version:page.context().browser().version(),node_version:process.version};
 await fs.writeFile(path.join(output,'report-preview-result.json'),JSON.stringify(result,null,2));
 assert.deepEqual(failures,[]);return result;
}

async function reverseExportAcceptance(page, cli) {
 const {createHash}=require('node:crypto');
 let docxAvailable=true;
 try {execFileSync(python,['-c','import docx'],{stdio:'ignore'});} catch {docxAvailable=false;}
 const materials=[['browser-notes.txt','Completed 12 customer follow-ups.'],['browser-next.md','Prepare the handover.']];
 await materialsPanel(page,false);await page.locator('#new-chat').click();
 await page.locator('#upload').setInputFiles(materials.map(([name,text])=>({name,mimeType:'text/plain',buffer:Buffer.from(text)})));
 await page.waitForFunction(()=>document.querySelectorAll('.source').length===2 && !document.getElementById('prompt').disabled);
 const c=cli(['conversations','list']).items[0];
 const savedSources=cli(['conversations','show','--conversation',c.id]).sources;
 // Review the same saved snapshots in both clients before explicitly selecting them.
 for(const [index,[name,text]] of materials.entries()){
  const saved=cli(['materials','show','--conversation',c.id,'--source',savedSources[index].id]);
  assert.equal(saved.text,text);assert.equal(saved.sha256,createHash('sha256').update(text).digest('hex'));
  const selected=page.locator('.source').nth(index).locator('input');await selected.uncheck();
  const view=page.getByRole('button',{name:'View saved material '+name,exact:true});
  await view.focus();await page.keyboard.press('Enter');
  await page.waitForFunction(()=>document.getElementById('material-text').textContent.length>0);
  assert.equal(await page.locator('#material-text').textContent(),saved.text);
  assert.ok((await page.locator('#material-meta').textContent()).includes(saved.sha256));
  assert.equal(await selected.isChecked(),false,'Viewing must not select material.');
  await page.keyboard.press('Escape');await page.locator('#material-preview').waitFor({state:'hidden'});
  assert.equal(await view.evaluate(e=>document.activeElement===e),true);
  await selected.check();
 }
 assert.equal(cli(['conversations','show','--conversation',c.id]).runs.length,0,'Viewing must not create a run.');
 await materialsPanel(page,false);await page.locator('#report-toggle').click();await page.locator('#prompt').fill('Make another report.');
 await page.locator('#consent').check();await page.locator('#send').click();
 await page.waitForFunction(()=>document.querySelectorAll('.artifact').length===1 && !document.getElementById('prompt').disabled);
 const old=cli(['conversations','show','--conversation',c.id]).artifacts[0];
 const args=['report','revise','--conversation',c.id,'--version',old.id,'--prompt','Shorten it.','--request-id','reverse-export-revision'];
 const preview=cli(args),done=cli([...args,'--confirm',preview.confirmation]);assert.equal(done.status,'completed');
 await page.reload();await materialsPanel(page,true);await page.waitForFunction(()=>document.querySelectorAll('.artifact').length===2);
 const middle=cli(['conversations','show','--conversation',c.id]).artifacts[0];
 assert.equal(middle.predecessor,old.id);
 await page.locator('.artifact').first().getByRole('button',{name:'Revise',exact:true}).click();
 await page.locator('#prompt').fill('Keep the next step and shorten the report again.');
 await page.locator('#consent').check();await page.locator('#send').click();
 await page.waitForFunction(()=>document.querySelectorAll('.artifact').length===3 && !document.getElementById('prompt').disabled);
 await page.reload();await materialsPanel(page,true);await page.waitForFunction(()=>document.querySelectorAll('.artifact').length===3);
 const versions=cli(['conversations','show','--conversation',c.id]).artifacts;
 assert.equal(versions[2].id,old.id);assert.equal(versions[1].id,middle.id);
 assert.equal(versions[0].predecessor,middle.id);
 const expectedSources=materials.map(([name,text],i)=>({id:savedSources[i].id,name,citation:'S'+(i+1),sha256:createHash('sha256').update(text).digest('hex')}));
 const exports=[];
 const selectedVersions=[[2,'old'],[1,'first-revision'],[0,'new']];
 for(const [index,label] of selectedVersions){
  const card=page.locator('.artifact').nth(index);
  // Open and dismiss the report preview with native keyboard activation.
  await card.getByRole('button',{name:'Preview',exact:true}).focus();await page.keyboard.press('Enter');
  await page.locator('#report-preview').waitFor();
  await page.waitForFunction(aid=>document.getElementById('report-preview-meta').textContent.includes(aid),versions[index].id);
  assert.match(await page.locator('#preview-content').innerText(),/12/);
  await page.keyboard.press('Escape');await page.locator('#report-preview').waitFor({state:'hidden'});
  for(const [format,button] of (docxAvailable?[['md','Markdown'],['docx','Word']]:[['md','Markdown']])){
   const download=page.waitForEvent('download');
   await card.getByRole('button',{name:button,exact:true}).click();
   const item=await download;assert.equal(await item.failure(),null);
   assert.equal(item.suggestedFilename(),'report-'+versions[index].id.slice(0,8)+'.'+format);
   const filename=path.join(output,'reverse-'+label+'.'+format);await item.saveAs(filename);
   if(format==='md'){
    const cliFile=path.join(output,'reverse-'+label+'-cli.md');
    cli(['export','--conversation',c.id,'--version',versions[index].id,'--format','md','--out',cliFile]);
    assert.deepEqual(await fs.readFile(filename),await fs.readFile(cliFile));
   }
   exports.push({label,format,version:versions[index].id,filename});
  }
  if(!docxAvailable){
   await card.getByRole('button',{name:'Word',exact:true}).click();
   await page.waitForFunction(()=>document.getElementById('document-notice').textContent.includes('Word export requires the optional extra'));
  }
 }
 const oldText=await fs.readFile(path.join(output,'reverse-old.md'),'utf8'),newText=await fs.readFile(path.join(output,'reverse-new.md'),'utf8');
 assert.notEqual(oldText,newText);assert.match(oldText,/## Risks/);assert.doesNotMatch(newText,/## Risks/);
 for(const version of versions){
  const artifact=await page.evaluate(async ({cid,aid})=>(await fetch('/api/conversations/'+cid+'/artifacts/'+aid+'/view')).json(),{cid:c.id,aid:version.id});
  assert.deepEqual(artifact.sources.map(({id,name,citation,sha256})=>({id,name,citation,sha256})),expectedSources);
  const label=selectedVersions.find(([index])=>versions[index].id===version.id)[1];
  const markdown=await fs.readFile(path.join(output,'reverse-'+label+'.md'),'utf8');
  assert.ok(markdown.endsWith(artifact.content));
  const fence=String.fromCharCode(96).repeat(3);
  const identity=JSON.parse(markdown.match(new RegExp(fence+'json\n([^\n]+)\n'+fence))[1]);
  assert.deepEqual(identity,{version_id:version.id,sources:expectedSources});
 }
 if(docxAvailable){
  const docxRead=JSON.parse(execFileSync(python,['-c',"import json,sys; from docx import Document; docs=[Document(f) for f in sys.argv[1:]]; print(json.dumps([dict(text='\\n'.join(p.text for p in doc.paragraphs),version_id=doc.core_properties.identifier) for doc in docs]))",...selectedVersions.map(([,label])=>path.join(output,'reverse-'+label+'.docx'))],{encoding:'utf8'}));
  assert.match(docxRead[0].text,/Risks/);assert.doesNotMatch(docxRead[1].text,/Risks/);
  for(const [position,[index]] of selectedVersions.entries()){
   const {text,version_id}=docxRead[position];
   assert.equal(version_id,versions[index].id);assert.ok(text.includes('Report version: '+version_id));
   for(const source of expectedSources){assert.ok(text.includes('['+source.citation+'] '+source.name));assert.ok(text.includes(source.sha256));}
  }
 }
 await page.screenshot({path:path.join(output,'p1-reverse-exports.png')});
 return {two_browser_materials:true,cli_browser_readback_before_selection:true,view_does_not_select_or_send:true,view_keyboard_focus_return:true,two_cross_client_revisions:true,cli_revision_preserves_predecessor:true,old_new_browser_markdown:true,exact_markdown_and_source_manifests:true,docx_readback:docxAvailable,docx_version_identity:docxAvailable,docx_unavailable_named_refusal:!docxAvailable,keyboard_preview_escape:true,exports:exports.map(({filename,...row})=>({...row,file:path.basename(filename)}))};
}

async function usabilityAcceptance(page, cli) {
 const original = cli(['conversations', 'list']).items[0];
 const saved = cli(['conversations', 'show', '--conversation', original.id]);
 const failures = [], checks = [];
 const readback = () => cli(['conversations', 'show', '--conversation', original.id]);
 const settle = () => page.waitForFunction(title => document.getElementById('rename').textContent === title && !document.getElementById('rename').disabled, readback().title);
 await page.addInitScript(() => {window.prompt = () => {throw new Error('prompt() is not supported');};});
 await page.reload();
 await page.locator('#conversations').getByRole('button', {name:original.title, exact:true}).click();
 await settle();
 const check = async (name, action) => {
  try {await action();checks.push(name);}
  catch(error) {failures.push({name, error:error.message});}
 };
 await check('page rename with native prompt unavailable', async () => {
  let writes = 0;
  page.on('request', request => {if(request.url().endsWith('/rename'))writes++;});
  await page.locator('#prompt').fill('Keep this unsent draft.');
  await page.locator('#rename').focus();await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', {name:'Rename conversation', exact:true});
  await dialog.waitFor({timeout:2000});
  const input = page.getByRole('textbox', {name:'Conversation title', exact:true});
  assert.equal(await input.inputValue(), original.title);
  assert.equal(await input.evaluate(e => document.activeElement === e && e.selectionStart === 0 && e.selectionEnd === e.value.length), true);
  await input.fill('Discard this title');await page.keyboard.press('Escape');
  assert.equal(await dialog.isVisible(), false);assert.equal(writes, 0);
  assert.equal(await page.locator('#rename').evaluate(e => document.activeElement === e), true);
  await page.locator('#rename').click();await input.fill('Discard this too');
  await page.getByRole('button', {name:'Cancel', exact:true}).click();assert.equal(writes, 0);
  await page.locator('#rename').click();assert.equal(await input.inputValue(), original.title);
  await input.fill('   ');await page.locator('#rename-save').click();
  assert.match(await page.locator('#rename-error').innerText(), /empty/i);assert.equal(writes, 0);
  await input.fill('界'.repeat(81));await input.press('Enter');
  assert.match(await page.locator('#rename-error').innerText(), /240.*UTF-8/i);assert.equal(writes, 0);
  await page.route('**/api/conversations/*/rename', route => route.fulfill({status:409,contentType:'application/json',body:JSON.stringify({error:'Injected rename refusal'})}), {times:1});
  await input.fill('Renamed browser conversation');await input.press('Enter');
  await page.getByText('Injected rename refusal', {exact:true}).waitFor();
  assert.equal(await input.inputValue(), 'Renamed browser conversation');
  assert.equal(readback().title, original.title);
  assert.equal(await page.locator('#rename-save').isEnabled(), true);
  // Hold one real write to prove duplicate submissions and dismissal are blocked.
  let release, entered;
  const gate = new Promise(resolve => {release = resolve;});
  const arrived = new Promise(resolve => {entered = resolve;});
  await page.route('**/api/conversations/*/rename', async route => {entered();await gate;await route.continue();}, {times:1});
  try {
   await page.locator('#rename-save').click();
   let timer;
   try {await Promise.race([arrived, new Promise((_, reject) => {timer = setTimeout(() => reject(new Error('Rename request did not reach the held route.')), 5000);})]);}
   finally {clearTimeout(timer);}
   assert.equal(await page.locator('#rename-save').isDisabled(), true);
   assert.equal(await page.locator('#rename-cancel').isDisabled(), true);
   await page.locator('#rename-form').evaluate(form => form.requestSubmit());
   await page.keyboard.press('Escape');assert.equal(await dialog.isVisible(), true);
   assert.equal(writes, 2);
  } finally {release();}
  await dialog.waitFor({state:'hidden'});await settle();
  assert.equal(readback().title, 'Renamed browser conversation');
  assert.equal(await page.locator('#rename').innerText(), 'Renamed browser conversation');
  assert.equal(await page.locator('#conversations').getByRole('button', {name:'Renamed browser conversation', exact:true}).count(), 1);
  assert.equal(await page.locator('#rename').evaluate(e => document.activeElement === e), true);
  assert.equal(await page.locator('#prompt').inputValue(), 'Keep this unsent draft.');
  await page.reload();await settle();
  assert.equal(await page.locator('#rename').innerText(), 'Renamed browser conversation');
  assert.equal(await page.locator('#prompt').inputValue(), 'Keep this unsent draft.');
  // Successful POST and failed list readback must not turn into a failed-save claim.
  await page.locator('#rename').click();await input.fill('界'.repeat(80));
  await page.route('**/api/conversations', route => route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'Injected list readback failure'})}), {times:1});
  await page.locator('#rename-save').click();await dialog.waitFor({state:'hidden'});await settle();
  assert.equal(readback().title, '界'.repeat(80));
  assert.match(await page.locator('#notice').innerText(), /saved.*refresh.*failed/i);
  await page.reload();await settle();
  await page.locator('#rename').click();await page.screenshot({path:path.join(output,'rename-desktop.png')});
  await input.fill('Unsaved after reload');await page.reload();await settle();
  assert.equal(await dialog.isVisible(), false);assert.equal(readback().title, '界'.repeat(80));
  await page.locator('#archive').click();await page.waitForFunction(() => document.getElementById('archive').textContent === 'Restore' && !document.getElementById('archive').disabled);
  assert.equal(await page.locator('#rename').isDisabled(), true);
  await page.locator('#archive').click();await settle();
  assert.deepEqual(readback().messages, saved.messages);assert.deepEqual(readback().runs, saved.runs);
  // Existing message matches must show the saved title, not an obsolete projection.
  await page.locator('#search').fill('Saved question 123');
  await page.locator('#search-results button').waitFor();
  await page.locator('#rename').click();await input.fill('Updated search title');
  await page.locator('#rename-save').click();await dialog.waitFor({state:'hidden'});await settle();
  assert.equal(await page.locator('#search-results button strong').innerText(), 'Updated search title');
  await page.route('**/api/search', route => route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'Injected search readback failure'})}), {times:1});
  await page.locator('#rename').click();await input.fill('Saved despite search failure');
  await page.locator('#rename-save').click();await dialog.waitFor({state:'hidden'});await settle();
  assert.equal(readback().title, 'Saved despite search failure');
  assert.match(await page.locator('#notice').innerText(), /saved.*search refresh failed.*Injected search readback failure/i);
  await page.locator('#search').fill('');
 });
 await check('mobile search entry and complete message navigation', async () => {
  await page.reload();await settle();
  const search = page.getByRole('searchbox', {name:'Search your workspace'});
  for (const width of [320,390,650,651,1440]) {
   await page.setViewportSize({width,height:844});
   await searchEntry(page);assert.equal(await search.isVisible(), true, `Search entry must work at ${width}px`);
   if(width<=767)await page.keyboard.press('Escape');
   assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `No horizontal overflow at ${width}px`);
  }
  await page.setViewportSize({width:390,height:844});await searchEntry(page);
  await page.locator('#new-chat').focus();await page.keyboard.press('Tab');
  assert.equal(await search.evaluate(e => document.activeElement === e), true);
  await search.fill('Saved question 123');
  const hit = page.locator('#search-results button');await hit.waitFor();assert.equal(await hit.count(), 1);
  await page.screenshot({path:path.join(output,'search-mobile.png'),fullPage:true});
  await hit.focus();await page.keyboard.press('Enter');
  await page.waitForFunction(() => document.activeElement?.classList.contains('search-hit'));
  assert.match(await page.locator('.search-hit').innerText(), /Saved question 123/);
  await searchEntry(page);await search.fill('no-matching-synthetic-message');
  await page.getByText('0 message matches', {exact:true}).waitFor();
  await search.fill(readback().title);await page.waitForFunction(() => document.querySelectorAll('#conversations button').length === 1);
  assert.equal(await page.locator('#conversations button').innerText(), readback().title);
  await search.fill('');await page.waitForFunction(() => document.getElementById('search-results').childElementCount === 0);
  assert.equal(await page.locator('#conversations button').count(), 1);
  await page.keyboard.press('Escape');
  // The same page dialog must also fit on a phone and leave the chat draft alone.
  await page.locator('#rename').click();await page.locator('#rename-dialog').waitFor();
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
  await page.screenshot({path:path.join(output,'rename-mobile.png')});
  await page.keyboard.press('Escape');
 });
 const result = {checks, failures, browser_version:page.context().browser().version(), viewport_widths:[320,390,650,651,1440]};
 await fs.writeFile(path.join(output,'usability-result.json'), JSON.stringify(result,null,2));
 assert.deepEqual(failures, []);
 return result;
}

async function layoutReviewAcceptance(page) {
 const failures=[],checks=[];
 async function check(name,fn){try{await fn();checks.push(name);}catch(e){failures.push({name,error:e.message});}}
 await check('fresh phone workspace exposes a named documents button',async()=>{
  const context=await page.context().browser().newContext({storageState:await page.context().storageState()});
  const fresh=await context.newPage();
  try{
   await fresh.setViewportSize({width:390,height:844});
   await fresh.route('**/api/conversations',route=>route.fulfill({status:200,contentType:'application/json',body:'{"items":[]}'}));
   await fresh.goto(new URL(page.url()).origin);
   await fresh.waitForFunction(()=>document.getElementById('model').textContent==='offline-fixture');
   assert.equal(await fresh.getByRole('button',{name:'Materials & drafts',exact:true}).count(),1);
  }finally{await context.close();}
 });
 await check('short phone branch review keeps consent and Send reachable',async()=>{
  await page.setViewportSize({width:320,height:568});
  await page.locator('.message.user .branch-action').last().click();
  await page.waitForFunction(()=>!document.getElementById('prompt').disabled);
  await page.locator('#send').click();await page.locator('#branch-preview').waitFor();
  const composer=await page.locator('.compose-area').boundingBox();
  await page.mouse.move(composer.x+2,Math.min(composer.y+30,500));await page.mouse.wheel(0,700);
  try {await page.waitForFunction(()=>document.getElementById('send').getBoundingClientRect().bottom<=innerHeight,null,{timeout:1500});}
  catch(e){throw new Error('Short-screen bounds: '+JSON.stringify(await page.evaluate(()=>Object.fromEntries(['main','.topbar','.conversation-heading','.compose-area','#composer','#send'].map(s=>{const e=document.querySelector(s),r=e.getBoundingClientRect();return [s,{top:r.top,bottom:r.bottom,client:e.clientHeight,scroll:e.scrollHeight,offset:e.scrollTop}];})))));}
  assert.equal(await page.locator('#send').evaluate(e=>{const r=e.getBoundingClientRect();return r.top>=0 && r.bottom<=innerHeight;}),true);

  assert.equal(await page.locator('#consent').evaluate(e=>{const r=e.getBoundingClientRect();return r.top>=0 && r.bottom<=innerHeight;}),true);
  await page.locator('#leave-branch').click();
 });
 await check('document errors remain visible inside the open drawer',async()=>{
  await page.setViewportSize({width:390,height:844});
  if(await page.locator('#branch-context').isVisible())await page.locator('#leave-branch').click();
  await page.locator('#sidebar-toggle').click();await page.locator('#new-chat').click();
  await page.locator('#upload').setInputFiles(Array.from({length:8},(_,i)=>({name:'synthetic-source-'+i+'-long-name-for-phone.txt',mimeType:'text/plain',buffer:Buffer.from('Synthetic source '+i)})));
  await page.waitForFunction(()=>document.querySelectorAll('.source').length===8);await materialsPanel(page,false);
  await page.locator('#report-toggle').click();await page.locator('#prompt').fill('Create a synthetic report.');
  await page.locator('#consent').check();await page.locator('#send').click();
  await page.locator('.artifact').waitFor();
  for(const [suffix,label] of [['docx','Word'],['view','Preview']]){
   await page.route('**/artifacts/*/'+suffix,route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'Injected '+label+' failure'})}),{times:1});
   await page.getByRole('button',{name:label,exact:true}).click();
   const alert=label==='Preview' ? page.locator('#report-preview-status') : page.getByRole('dialog',{name:'Materials & drafts',exact:true}).getByRole('alert');
   await alert.filter({hasText:'Injected '+label+' failure'}).waitFor({timeout:2000});
   assert.equal(await alert.evaluate(e=>{const r=e.getBoundingClientRect();return r.top>=0 && r.bottom<=innerHeight;}),true,'Document error must intersect the phone viewport after a scrolled action.');
  }
 });
 const result={checks,failures};await fs.writeFile(path.join(output,'layout-review-result.json'),JSON.stringify(result,null,2));
 assert.deepEqual(failures,[]);return result;
}

async function factReviewAcceptance(page, cli, fixtureRoot) {
 const checks=[],posts=[];
 const fixture=JSON.parse(await fs.readFile(path.join(fixtureRoot,'seeded.json'),'utf8'));
 const conversation=cli(['conversations','show','--conversation',fixture.conversation_id]);
 const version=fixture.versions.at(-1).id;
 const expected=cli(['report','review','--conversation',conversation.id,'--version',version]);
 page.on('request',request=>{if(request.method()==='POST')posts.push(new URL(request.url()).pathname);});
 await page.getByRole('button',{name:conversation.title,exact:true}).click();
 await materialsPanel(page,true);await page.locator('.artifact').first().waitFor();
 await page.getByRole('button',{name:'Preview',exact:true}).first().click();
 await page.waitForFunction(id=>document.getElementById('report-preview-meta').textContent.includes(id),version);
 await page.getByRole('button',{name:'Fact review',exact:true}).click();
 await page.locator('#report-review').waitFor({state:'visible'});
 assert.equal(await page.locator('#report-review input[type=checkbox]').count(),5);
 assert.equal(await page.locator('#report-review input[type=checkbox]:checked').count(),0);
 assert.ok((await page.locator('#report-review').innerText()).includes(expected.content_sha256));
 assert.match(await page.locator('#report-review').innerText(),/not.*verify|manual review/i);
 for(const material of expected.materials){
  assert.ok((await page.locator('#report-review').textContent()).includes(material.text));
  assert.ok((await page.locator('#report-review').textContent()).includes(material.sha256));
 }
 await page.locator('#report-review input[type=checkbox]').first().check();
 assert.match(await page.locator('#report-review-status').innerText(),/1 of 5/);
 checks.push('exact shared CLI/browser report and complete source identities; five manual checks');
 await page.locator('#report-review-open').focus();await page.keyboard.press('Escape');
 await page.locator('#report-preview').waitFor({state:'hidden',timeout:2500});
 checks.push('keyboard Escape clears the current review');
 for(const width of [320,390,1440]){
  await page.setViewportSize({width,height:844});
  await page.getByRole('button',{name:'Preview',exact:true}).first().click();
  await page.getByRole('button',{name:'Fact review',exact:true}).click();
  await page.locator('#report-review').waitFor({state:'visible'});
  assert.equal(await page.locator('#report-review input[type=checkbox]:checked').count(),0);
  await page.locator('#report-review details').first().locator('summary').click();
  const metrics=await page.locator('#report-preview').evaluate(e=>({client:e.clientWidth,scroll:e.scrollWidth}));
  assert.ok(metrics.scroll<=metrics.client+1,'Fact review must wrap source text and identities at '+width+'px: '+JSON.stringify(metrics));
  await page.screenshot({path:path.join(output,'fact-review-'+width+'.png')});
  await page.locator('#close-preview').click();await page.locator('#report-preview').waitFor({state:'hidden'});
 }
 checks.push('review and original material fit 320/390/1440 pixel viewports');
 await page.getByRole('button',{name:'Preview',exact:true}).first().click();
 await page.getByRole('button',{name:'Fact review',exact:true}).click();
 await page.locator('#report-review').waitFor({state:'visible'});
 for(const width of [320,390,1440])await page.setViewportSize({width,height:844});
 await page.locator('#report-review-open').focus();await page.keyboard.press('Escape');
 await page.locator('#report-preview').waitFor({state:'hidden',timeout:2500});
 checks.push('open report review cross-breakpoint Escape regression passed');

 assert.ok(!posts.some(pathname=>pathname.endsWith('/runs') || pathname.endsWith('/confirmed')));
 assert.deepEqual(cli(['conversations','show','--conversation',conversation.id]),conversation);
 checks.push('Escape/reopen clears marks and review creates no model request or conversation write');
 return {checks,conversation:conversation.id,version,source_ids:expected.sources.map(s=>s.id),posts};
}

async function layoutAcceptance(page, cli) {
 const checks = [];
 const original = cli(['conversations', 'list']).items[0];
 await page.waitForFunction(title => document.getElementById('rename').textContent === title && !document.getElementById('prompt').disabled, original.title);
 assert.equal(await page.locator('.materials').isVisible(), false, 'Materials should open from a visible control, leaving the conversation centered.');
 await page.locator('#prompt').fill('Retain this layout draft.');
 await page.locator('#materials-toggle').click();
 await page.getByRole('dialog', {name:'Materials & drafts', exact:true}).waitFor();
 await page.locator('#close-materials').focus();await page.keyboard.press('Shift+Tab');
 assert.equal(await page.evaluate(() => document.getElementById('materials-panel').contains(document.activeElement)), true, 'The modal traps keyboard focus.');
 await page.keyboard.press('Escape');
 assert.equal(await page.locator('#materials-toggle').evaluate(e => document.activeElement === e), true);
 assert.equal(await page.locator('#prompt').inputValue(), 'Retain this layout draft.');
 checks.push('document drawer entry, focus trap, Escape and retained draft');
 for (const width of [320,390,650,768,900,1440]) {
  await page.setViewportSize({width,height:844});
  assert.equal(await page.locator('#model-choice').isVisible(), true);
  assert.equal(await page.locator('#materials-toggle').isVisible(), true);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `No horizontal overflow at ${width}px`);
  if (width <= 767) {
   assert.equal(await page.locator('#search').isVisible(), false);
   await page.locator('#search-toggle').click();
   assert.equal(await page.locator('#search').evaluate(e => document.activeElement === e), true);
   await page.keyboard.press('Escape');
   assert.equal(await page.locator('#search-toggle').evaluate(e => document.activeElement === e), true);
  } else assert.equal(await page.locator('#search').isVisible(), true);
 }
 checks.push('visible model, documents and search entry at six widths');
 await page.setViewportSize({width:390,height:844});
 await page.locator('#search-toggle').click();
 await page.locator('#search').fill('Saved question 123');
 await page.locator('#search-results button').click();
 await page.waitForFunction(() => document.activeElement?.classList.contains('search-hit'));
 assert.equal(await page.locator('#sidebar-panel').isVisible(), false);
 assert.match(await page.locator('.search-hit').innerText(), /Saved question 123/);
 checks.push('phone search closes navigation and focuses the exact message');
 await page.locator('#sidebar-toggle').click();
 await page.setViewportSize({width:900,height:844});
 await page.locator('#prompt').click();
 assert.equal(await page.evaluate(() => document.querySelectorAll(':modal').length), 0);
 await page.setViewportSize({width:390,height:844});
 assert.equal(await page.locator('#sidebar-panel').isVisible(), false);
 await page.locator('#sidebar-toggle').click();
 await page.locator('#search').fill('');
 await materialsPanel(page,false);await page.locator('#new-chat').click();
 assert.equal(await page.locator('#sidebar-panel').isVisible(), false);
 assert.equal(await page.locator('.welcome').isVisible(), true);
 assert.equal(await page.locator('#prompt').evaluate(e => document.activeElement === e), true);
 await page.locator('#weekly').click();
 assert.equal(await page.locator('#report-toggle').getAttribute('aria-pressed'), 'true');
 checks.push('breakpoint clears modal state; new chat retains useful welcome shortcuts');
 await page.screenshot({path:path.join(output,'chat-layout-mobile.png')});
 await page.setViewportSize({width:1440,height:1000});
 await page.screenshot({path:path.join(output,'chat-layout-desktop.png')});
 return {checks, viewport_widths:[320,390,650,768,900,1440], browser_version:page.context().browser().version()};
}

async function composerAcceptance(page, cli, fixtureRoot) {
 page.setDefaultTimeout(4000);
 const checks=[], failures=[], posts=[];
 page.on('request',request=>{const pathname=new URL(request.url()).pathname;if(request.method()==='POST' && /\/(confirmed|runs)$/.test(pathname))posts.push({cid:pathname.split('/')[3],body:request.postDataJSON()});});
 const reset=async()=>{
  await page.setViewportSize({width:1440,height:1000});
  await page.locator('#new-chat').click();
  await page.waitForFunction(()=>!document.getElementById('prompt').disabled);
  await page.locator('#prompt').fill('');
 };
 const check=async(name,action)=>{
  try{await reset();await action();checks.push(name);}
  catch(error){failures.push({name,error:error.message});}
 };
 await check('startup keeps editing locked until the matching draft has been restored',async()=>{
  const context=await page.context().browser().newContext({storageState:await page.context().storageState()});
  const fresh=await context.newPage();
  let release,arrived,dispatches=0;
  const gate=new Promise(resolve=>{release=resolve;}),requested=new Promise(resolve=>{arrived=resolve;});
  fresh.on('request',request=>{if(request.method()==='POST' && /\/(confirmed|runs)$/.test(new URL(request.url()).pathname))dispatches++;});
  await fresh.route('**/api/project',async route=>{arrived();await gate;await route.continue();},{times:1});
  try{
   await fresh.goto(page.url());
   let timer;try{await Promise.race([requested,new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error('Startup did not reach project hydration.')),4000);})]);}finally{clearTimeout(timer);}
   for(const id of ['prompt','upload','report-toggle','consent','send'])assert.equal(await fresh.locator('#'+id).isDisabled(),true,id+' must be locked while saved drafts are loading.');
   release();await fresh.waitForFunction(()=>!document.getElementById('prompt').disabled);
   await fresh.locator('#new-chat').click();await fresh.locator('#prompt').fill('Typed after hydration');
   await fresh.reload();await fresh.waitForFunction(()=>!document.getElementById('prompt').disabled);
   assert.equal(await fresh.locator('#prompt').inputValue(),'Typed after hydration');
   assert.equal(await fresh.locator('#consent').isChecked(),false);assert.equal(dispatches,0);
  }finally{release();await context.close();}
 });
 await check('blank messages cannot be sent by button or Enter',async()=>{
  assert.equal(await page.locator('#send').isDisabled(),true);
  const count=posts.length;
  await page.locator('#prompt').fill('   \n  ');
  assert.equal(await page.locator('#send').isDisabled(),true);
  await page.locator('#consent').check();await page.locator('#prompt').press('Enter');
  assert.equal(posts.length,count);
 });
 await check('Enter without consent preserves text and focuses confirmation',async()=>{
  const count=posts.length;
  await page.locator('#prompt').fill('Keep this exact question.');
  await page.locator('#prompt').press('Enter');
  assert.equal(await page.locator('#prompt').inputValue(),'Keep this exact question.');
  assert.equal(await page.locator('#consent').evaluate(e=>e===document.activeElement),true);
  assert.match(await page.locator('#notice').innerText(),/Confirm sending/);
  assert.equal(posts.length,count);
  await page.locator('#consent').check();
  assert.equal(posts.length,count,'Consent alone must never send.');
 });
 await check('Enter sends once through the existing receipt path and restores focus',async()=>{
  const count=posts.length;
  await page.locator('#prompt').fill('An ordinary keyboard question');
  await page.locator('#consent').check();
  const sent=page.waitForRequest(r=>r.method()==='POST' && r.url().endsWith('/confirmed'),{timeout:2500});
  await page.locator('#prompt').press('Enter');await sent;
  await page.locator('#messages > .message.assistant').waitFor();
  await page.waitForFunction(()=>!document.getElementById('prompt').disabled);
  assert.equal(posts.length,count+1);
  assert.equal(posts[count].body.message.prompt,'An ordinary keyboard question');
  assert.equal(await page.locator('#messages > .message.user').first().innerText().then(t=>t.includes('An ordinary keyboard question')),true);
  assert.equal(await page.locator('#prompt').inputValue(),'');
  assert.equal(await page.locator('#send').isDisabled(),true);
  assert.equal(await page.locator('#prompt').evaluate(e=>e===document.activeElement),true);
  assert.equal(await page.locator('#consent').isChecked(),false);
 });
 await check('definite preview and submission rejections retain the draft and return focus',async()=>{
  for(const suffix of ['preview','confirmed']){
   await page.route('**/api/conversations/*/'+suffix,route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'Injected '+suffix+' rejection',request_not_accepted:true})}),{times:1});
   await page.locator('#prompt').fill('Retain this rejected draft');await page.locator('#consent').check();
   await page.locator('#prompt').press('Enter');
   await page.waitForFunction(suffix=>document.getElementById('notice').textContent.includes('Injected '+suffix+' rejection') && !document.getElementById('prompt').disabled,suffix);
   assert.equal(await page.locator('#prompt').inputValue(),'Retain this rejected draft');
   assert.equal(await page.locator('#prompt').evaluate(e=>e===document.activeElement),true,'Definitively rejected sends must return focus to the retained draft.');
   assert.equal(await page.locator('#pending-message').count(),0);
  }
 });
 await check('Shift+Enter and pasted multiline drafts survive reload and resize',async()=>{
  const count=posts.length;
  await page.locator('#prompt').fill('First line');
  await page.locator('#prompt').press('Shift+Enter');await page.locator('#prompt').pressSequentially('Second line');
  assert.equal(await page.locator('#prompt').inputValue(),'First line\nSecond line');
  const text='Pasted line\n'.repeat(14)+'Last line';
  await page.locator('#prompt').fill(text);
  const tall=await page.locator('#prompt').evaluate(e=>e.getBoundingClientRect().height);
  assert.ok(tall>100 && tall<=240,'Multiline editor should grow and stay bounded.');
  await page.reload();await page.waitForFunction(()=>!document.getElementById('prompt').disabled);
  assert.equal(await page.locator('#prompt').inputValue(),text);
  assert.ok(await page.locator('#prompt').evaluate(e=>e.getBoundingClientRect().height)>100,'Restored draft should resize.');
  await page.locator('#prompt').fill('Short');
  assert.ok(await page.locator('#prompt').evaluate(e=>e.getBoundingClientRect().height)<tall,'Short draft should shrink.');
  assert.equal(posts.length,count);
 });
 await check('rejected oversized drafts survive reload and switching, then send only after shortening and fresh consent',async()=>{
  const count=posts.length,text='Long draft to shorten. '.repeat(600);
  await page.locator('#prompt').fill(text);await page.locator('#consent').check();
  const rejected=page.waitForResponse(r=>r.url().endsWith('/preview') && r.status()===400);
  await page.locator('#prompt').press('Enter');await rejected;
  await page.waitForFunction(()=>!document.getElementById('prompt').disabled && /Message exceeds/.test(document.getElementById('notice').textContent));
  assert.equal((await page.locator('#prompt').inputValue())===text,true,'A refused message must remain editable.');
  assert.equal(posts.length,count,'Admission must reject before dispatch.');
  const current=cli(['conversations','list']).items[0];
  assert.deepEqual(cli(['conversations','show','--conversation',current.id]).runs,[]);
  await page.reload();await page.waitForFunction(()=>!document.getElementById('prompt').disabled);
  assert.equal((await page.locator('#prompt').inputValue())===text,true,'Reload must not erase the rejected draft.');
  assert.equal(await page.locator('#consent').isChecked(),false);
  await page.locator('#new-chat').click();await page.locator('#prompt').fill('A separate draft');
  await page.locator('#conversations').getByRole('button',{name:current.title,exact:true}).first().click();
  await page.waitForFunction(()=>!document.getElementById('prompt').disabled);
  assert.equal((await page.locator('#prompt').inputValue())===text,true,'Switching must recover the oversized draft.');
  assert.equal(await page.locator('#consent').isChecked(),false);assert.equal(posts.length,count);
  await page.locator('#prompt').fill('A shorter reviewed question');
  await page.locator('#prompt').press('Enter');
  assert.equal(await page.locator('#consent').evaluate(e=>e===document.activeElement),true);
  assert.equal(posts.length,count,'Shortening a rejected draft must not imply consent.');
  await page.locator('#consent').check();await page.locator('#prompt').press('Enter');
  await page.waitForFunction(()=>document.querySelector('#messages > .assistant') && !document.getElementById('prompt').disabled);
  assert.equal(posts.length,count+1);assert.equal(posts[count].body.message.prompt,'A shorter reviewed question');
  const saved=cli(['conversations','show','--conversation',current.id]);
  assert.equal(saved.runs.length,1);assert.equal(saved.messages.length,2);
 });
 await check('IME confirmation, keyCode 229, held Enter and modified Enter do not send',async()=>{
  const count=posts.length;
  await page.locator('#prompt').fill('中文输入法');await page.locator('#consent').check();
  await page.locator('#prompt').dispatchEvent('compositionstart');
  await page.locator('#prompt').evaluate(e=>{e.value='中文输入法确认';e.dispatchEvent(new InputEvent('input',{bubbles:true,data:'确认',inputType:'insertCompositionText',isComposing:true}));});
  for(const isComposing of [true,false])assert.equal(await page.locator('#prompt').evaluate((e,isComposing)=>e.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true,cancelable:true,isComposing})),isComposing),true,'IME confirmation must remain uncancelled.');
  await page.locator('#prompt').dispatchEvent('compositionend',{data:'确认'});
  assert.equal(await page.locator('#prompt').inputValue(),'中文输入法确认');
  await page.locator('#consent').check();
  assert.equal(await page.locator('#prompt').evaluate(e=>e.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',keyCode:229,bubbles:true,cancelable:true}))),true,'Legacy IME confirmation must remain uncancelled.');
  await page.locator('#prompt').dispatchEvent('keydown',{key:'Enter',repeat:true,bubbles:true,cancelable:true});
  for(const modifier of ['ctrlKey','metaKey','altKey'])await page.locator('#prompt').dispatchEvent('keydown',{key:'Enter',[modifier]:true,bubbles:true,cancelable:true});
  assert.equal(posts.length,count);assert.equal(await page.locator('#consent').isChecked(),true);
  const sent=page.waitForRequest(r=>r.method()==='POST' && r.url().endsWith('/confirmed'),{timeout:2500});
  await page.locator('#prompt').press('Enter');await sent;
  await page.waitForFunction(()=>document.querySelector('#messages > .assistant') && !document.getElementById('prompt').disabled);
  assert.equal(posts.length,count+1);
 });
 await check('partial uploads disclose saved material and failed readback cannot silently select it',async()=>{
  const count=posts.length;
  await page.locator('#upload').setInputFiles([
   {name:'visible-first.txt',mimeType:'text/plain',buffer:Buffer.from('Visible material')},
   {name:'too-large.txt',mimeType:'text/plain',buffer:Buffer.alloc(12*1024+1,65)}
  ]);
  const source=page.locator('.source').filter({hasText:'visible-first.txt'});await source.waitFor();
  assert.equal(await source.locator('input').isChecked(),true);
  assert.match(await page.locator('#document-notice').innerText(),/12 KiB/);
  await source.locator('input').uncheck();await materialsPanel(page,false);
  await page.locator('#prompt').fill('Continue without the removed material');await page.locator('#consent').check();await page.locator('#prompt').press('Enter');
  await page.waitForFunction(()=>document.querySelector('#messages > .assistant') && !document.getElementById('prompt').disabled);
  assert.deepEqual(posts[count].body.message.source_ids,[]);
  await reset();
  await page.route('**/api/conversations/*',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'Injected upload readback failure'})}),{times:1});
  await page.locator('#upload').setInputFiles({name:'saved-unselected.txt',mimeType:'text/plain',buffer:Buffer.from('Saved, not verified in the page')});
  await page.waitForFunction(()=>!document.getElementById('prompt').disabled && /saved.*refresh failed/i.test(document.getElementById('notice').textContent));
  assert.equal(await page.locator('.source').count(),0);
  await page.locator('#prompt').fill('Continue without unverified material');await page.locator('#consent').check();await page.locator('#prompt').press('Enter');
  await page.waitForFunction(()=>document.querySelector('#messages > .assistant') && !document.getElementById('prompt').disabled);
  assert.equal(posts.length,count+2);assert.deepEqual(posts[count+1].body.message.source_ids,[]);
  await materialsPanel(page,true);
  assert.equal(await page.locator('.source').filter({hasText:'saved-unselected.txt'}).locator('input').isChecked(),false);
  await materialsPanel(page,false);
 });
 await check('phone editor remains bounded with visible shortcuts and a reachable send action',async()=>{
  for(const width of [320,390,1440]){
   await page.setViewportSize({width,height:568});
   await page.locator('#prompt').fill('A long wrapped question on a small screen. '.repeat(80));
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   const send=await page.locator('#send').boundingBox();
   assert.ok(send.y>=0 && send.y+send.height<=568,'Send must stay inside the viewport.');
   assert.match(await page.locator('#composer-hint').innerText(),/Enter.*send.*Shift.*Enter.*newline/i);
   assert.match(await page.locator('#prompt').getAttribute('aria-describedby'),/composer-hint/);
   await page.screenshot({path:path.join(output,'composer-'+width+'.png')});
  }
 });
 // Keep this last: a failed assertion must still release the held fixture provider.
 await check('running turn, duplicate protection, Stop and explicit retry form one complete loop',async()=>{
  const count=posts.length;
  await page.locator('#prompt').fill('hold-browser');await page.locator('#consent').check();
  const sent=page.waitForRequest(r=>r.method()==='POST' && r.url().endsWith('/confirmed'),{timeout:2500});
  try{
   await page.locator('#prompt').press('Enter');await sent;await page.locator('#stop').waitFor();
   assert.equal(await page.locator('#send').isVisible(),false,'Stop occupies the send action while running.');
   assert.equal(await page.locator('#messages').getAttribute('aria-busy'),'true');
   assert.match(await page.locator('#pending-message').innerText(),/hold-browser/);
   assert.equal(await page.locator('#pending-message').getAttribute('data-pending'),'true');
   await page.locator('#prompt').dispatchEvent('keydown',{key:'Enter',repeat:true,bubbles:true,cancelable:true});
   await page.locator('#composer').evaluate(e=>e.requestSubmit());
   assert.equal(posts.length,count+1);
   await page.screenshot({path:path.join(output,'composer-running.png')});
   const stopAccepted=page.waitForResponse(r=>r.url().endsWith('/stop') && r.status()===200);
   await page.getByRole('button',{name:'Stop',exact:true}).click();await stopAccepted;
   await fs.writeFile(path.join(fixtureRoot,'hold-browser.release'),'release');
   await page.getByRole('button',{name:'Review & retry',exact:true}).waitFor();
   assert.equal(await page.locator('#messages').getAttribute('aria-busy'),'false');
   assert.equal(await page.locator('#pending-message').count(),0,'Cancelled text must not look saved.');
   const cancelled=cli(['conversations','show','--conversation',posts[count].cid]);
   assert.equal(cancelled.runs[0].status,'cancelled');assert.equal(cancelled.messages.length,0);
   await page.getByRole('button',{name:'Review & retry',exact:true}).click();
   assert.equal(await page.locator('#prompt').inputValue(),'hold-browser');
   assert.equal(await page.locator('#consent').isChecked(),false);
   assert.equal(await page.locator('#prompt').evaluate(e=>e===document.activeElement),true);
   assert.equal(posts.length,count+1,'Retry restores a draft without automatically sending.');
   await page.locator('#consent').check();await page.locator('#prompt').press('Enter');
   await page.waitForFunction(()=>document.querySelector('#messages > .assistant') && !document.getElementById('prompt').disabled);
   assert.equal(posts.length,count+2);assert.equal(await page.locator('#pending-message').count(),0);
   assert.equal(await page.locator('#messages > .message.user').count(),1);
  }finally{await fs.writeFile(path.join(fixtureRoot,'hold-browser.release'),'release');}
 });
 const result={checks,failures,browser_version:page.context().browser().version()};
 await fs.writeFile(path.join(output,'composer-result.json'),JSON.stringify(result,null,2));
 assert.deepEqual(failures,[]);return result;
}

async function docxStructureAcceptance(page, cli, fixtureRoot) {
 const {createHash}=require('node:crypto');
 const seeded=JSON.parse(await fs.readFile(path.join(fixtureRoot,'seeded.json'),'utf8'));
 const cid=seeded.conversation_id;
 await page.getByRole('button',{name:'Saved Word structures',exact:true}).click();
 await materialsPanel(page,true);await page.waitForFunction(()=>document.querySelectorAll('.artifact').length===2);
 const original=cli(['conversations','show','--conversation',cid]);
 assert.equal(original.runs.length,2,'Only the two directly seeded completed records exist.');
 assert.equal(original.sources.length,2);
 const state=()=>page.evaluate(()=>({
  prompt:document.getElementById('prompt').value,
  consent:document.getElementById('consent').checked,
  selection:[...document.querySelectorAll('.source input')].map(input=>input.checked),
  sources:[...document.querySelectorAll('.source')].map(element=>element.textContent),
  drafts:Object.entries(sessionStorage).filter(([key])=>key.startsWith('pocketchat.draft.')).sort(),
 }));
 await page.locator('.source').nth(0).locator('input').check();
 await page.locator('.source').nth(1).locator('input').uncheck();
 for(const source of seeded.sources){
  const prior=(await state()).selection;
  await page.getByRole('button',{name:'View saved material '+source.name,exact:true}).click();
  await page.waitForFunction(text=>document.getElementById('material-text').textContent===text,source.text);
  assert.ok((await page.locator('#material-meta').textContent()).includes(source.sha256));
  await page.locator('#close-material').click();
  assert.deepEqual((await state()).selection,prior,'Reading a source must not change its selection.');
  assert.equal(cli(['materials','show','--conversation',cid,'--source',source.id]).text,source.text);
 }
 await materialsPanel(page,false);
 await page.locator('#prompt').fill('Unsent draft retained while downloading Word.');
 await page.locator('#consent').check();
 await materialsPanel(page,true);
 const before=await state();assert.deepEqual(before.selection,[true,false]);assert.equal(before.consent,true);
 const exports=[];
 for(const [position,artifact] of seeded.versions.entries()){
  const index=original.artifacts.findIndex(item=>item.id===artifact.id);assert.ok(index>=0);
  const card=page.locator('.artifact').nth(index);
  const endpoint='/api/conversations/'+cid+'/artifacts/'+artifact.id+'/docx';
  const responsePromise=page.waitForResponse(response=>new URL(response.url()).pathname===endpoint);
  const downloadPromise=page.waitForEvent('download');
  await card.getByRole('button',{name:'Word',exact:true}).click();
  const response=await responsePromise;assert.equal(response.status(),200);assert.equal(response.request().method(),'GET');
  const download=await downloadPromise;assert.equal(await download.failure(),null);
  assert.equal(download.suggestedFilename(),'report-'+artifact.id.slice(0,8)+'.docx');
  const filename=path.join(output,'structure-'+position+'-browser.docx');await download.saveAs(filename);
  const bytes=await fs.readFile(filename),hash=createHash('sha256').update(bytes).digest('hex');
  const headers=await response.allHeaders();assert.equal(headers['x-content-sha256'],hash);
  assert.equal(headers['content-type'],'application/vnd.openxmlformats-officedocument.wordprocessingml.document');
  const cliFile=path.join(output,'structure-'+position+'-cli.docx');
  const receipt=cli(['export','--conversation',cid,'--version',artifact.id,'--format','docx','--out',cliFile]);
  assert.equal(receipt.version,artifact.id);assert.equal(receipt.format,'docx');
  assert.deepEqual(await state(),before,'Word download must preserve source, selection, draft and consent state.');
  const saved=await page.evaluate(async ({cid,aid})=>(await fetch('/api/conversations/'+cid+'/artifacts/'+aid+'/view')).json(),{cid,aid:artifact.id});
  assert.deepEqual(saved,artifact,'A download must not replace an immutable saved report.');
  exports.push({artifact,browser:filename,cli:cliFile,sha256:hash,bytes:bytes.length});
 }
 const readback=JSON.parse(execFileSync(python,['-c',
  "import json,sys; from pathlib import Path; from tests.test_office_docx_delivery import inspect_docx_delivery; rows=json.load(sys.stdin); results=[]\nfor row in rows:\n browser=inspect_docx_delivery(Path(row['browser']).read_bytes(),row['artifact']); cli=inspect_docx_delivery(Path(row['cli']).read_bytes(),row['artifact']); assert {k:v for k,v in browser.items() if k not in ('sha256','bytes')}=={k:v for k,v in cli.items() if k not in ('sha256','bytes')}; results.append(dict(browser=browser,cli=cli))\nprint(json.dumps(results))"],
  {cwd:root,input:JSON.stringify(exports),encoding:'utf8',timeout:15000}));
 assert.equal(readback.length,2);assert.notEqual(readback[0].browser.version_id,readback[1].browser.version_id);
 assert.notDeepEqual(readback[0].browser.tables,readback[1].browser.tables);
 assert.equal(readback[0].browser.source_manifest.length,1);assert.equal(readback[1].browser.source_manifest.length,2);
 await fs.writeFile(path.join(output,'docx-package-readback.json'),JSON.stringify(readback,null,2));
 assert.deepEqual(cli(['conversations','show','--conversation',cid]),original);
 const refusals=await page.evaluate(async ({cid,foreign,aid})=>{
  const results=[];
  for(const [owner,version] of [[foreign,aid],[cid,'f'.repeat(32)]]){
   const response=await fetch('/api/conversations/'+owner+'/artifacts/'+version+'/docx');
   results.push({status:response.status,body:await response.text()});
  }return results;
 },{cid,foreign:seeded.foreign_id,aid:seeded.versions[0].id});
 for(const refusal of refusals){assert.equal(refusal.status,404);assert.doesNotMatch(refusal.body,/Original report|Owned evidence/);}
 await materialsPanel(page,false);await page.locator('#archive').click();
 await page.waitForFunction(()=>document.getElementById('archive').textContent==='Restore');
 assert.equal(await page.locator('#consent').isChecked(),false,'Archiving intentionally clears consent.');
 await page.reload();await page.waitForFunction(()=>document.getElementById('archive').textContent==='Restore');
 assert.equal(await page.locator('#prompt').inputValue(),before.prompt);
 await materialsPanel(page,true);await page.waitForFunction(()=>document.querySelectorAll('.artifact').length===2);
 assert.deepEqual((await state()).selection,before.selection);
 assert.deepEqual((await state()).sources,before.sources);
 assert.equal(await page.locator('#consent').isChecked(),false,'Reload must not restore sending consent.');
 const archived=cli(['conversations','show','--conversation',cid]);
 assert.deepEqual(archived,{...original,archived:true});
 await materialsPanel(page,false);await page.locator('#archive').click();
 await page.waitForFunction(()=>document.getElementById('archive').textContent==='Archive');
 assert.deepEqual(cli(['conversations','show','--conversation',cid]),original);
 const backup=path.join(output,'browser-readonly-backup.json');cli(['backup','--out',backup]);
 assert.deepEqual(await fs.readFile(backup),await fs.readFile(path.join(fixtureRoot,'baseline.json')),
  'Downloads and an archive/restore round trip must leave original records unchanged.');
 await fs.writeFile(path.join(output,'browser-state-receipt.json'),JSON.stringify({before,after:await state(),refusals},null,2));
 return {mode:'docx-structure',real_word_downloads:2,real_live_cli_exports:2,exact_old_new_saved_versions:true,
  frozen_source_manifests:true,native_tables_numbering_headings_literal_code:true,download_state_preserved:true,
  archive_reopen_restore:true,source_readback_unchanged:true,foreign_missing_refused:true,records_unchanged:true,
  seeded_completed_records:2,model_requests_for_setup:0,manual_word_visual_acceptance:'not run',
  exports:exports.map(({artifact,browser,cli,sha256,bytes})=>({version_id:artifact.id,browser:path.basename(browser),cli:path.basename(cli),sha256,bytes}))};
}

async function reportTargetAcceptance(page,cli,send,fixtureRoot) {
 const {createHash}=require('node:crypto'),hash=text=>createHash('sha256').update(text).digest('hex');
 const seeded=JSON.parse(await fs.readFile(path.join(fixtureRoot,'seeded.json'),'utf8'));
 const cid=seeded.conversation_id,original=seeded.artifact,checks=[],exports=[],receipts=[];
 const result={mode:'report-target',checks,exports,receipts,versions:[original.id],provider_requests:null};
 const save=()=>fs.writeFile(path.join(output,'report-target-result.json'),JSON.stringify(result,null,2));
 const read=endpoint=>page.evaluate(async endpoint=>{const r=await fetch(endpoint);if(!r.ok)throw new Error('Read failed '+r.status);return r.json();},endpoint);
 const artifact=aid=>read('/api/conversations/'+cid+'/artifacts/'+aid+'/view');
 const inspect=aid=>cli(['report','inspect','--conversation',cid,'--version',aid]);
 const show=()=>cli(['conversations','show','--conversation',cid]);
 const card=index=>page.locator('.artifact').nth(index);
 const select=async(aid,starts)=>{
  await materialsPanel(page,true);const c=show(),index=c.artifacts.findIndex(a=>a.id===aid);assert.ok(index>=0);
  await card(index).getByRole('button',{name:'Preview',exact:true}).click();
  await page.locator('#report-document-open').click();await page.locator('#report-document').waitFor({state:'visible'});
  const model=inspect(aid),block=model.blocks.find(b=>b.text.startsWith(starts));assert.ok(block,starts);
  const row=page.locator('.report-current .report-block').filter({has:page.locator('pre').filter({hasText:starts})});
  await row.getByRole('button',{name:'Revise this block '+block.id+' in report version '+aid,exact:true}).click();
  await page.locator('#report-target').waitFor({state:'visible'});
  assert.equal(await page.locator('#report-target-text').textContent(),block.text);
  assert.ok((await page.locator('#report-target-meta').textContent()).includes(hash(block.text)));
  return block;
 };
 const compose=async prompt=>{await materialsPanel(page,false);await page.locator('#prompt').fill(prompt);};
 const preview=async prompt=>{
  await compose(prompt);await page.locator('#send').click();await page.locator('#context-preview').waitFor({state:'visible'});
  const payload=JSON.parse(await page.locator('#context-payload').textContent());
  const envelope=JSON.parse(payload.messages.at(-1).content.split('\n').slice(1).join('\n'));
  assert.ok(envelope.report_target);assert.equal(envelope.report_target.block,await page.locator('#report-target-text').textContent());
  assert.equal(await page.locator('#consent').isChecked(),false);await page.locator('#close-context-preview').click();
  await page.locator('#consent').check();return envelope;
 };
 const waitFinished=async()=>{
  await page.waitForFunction(()=>!document.getElementById('prompt').disabled && document.getElementById('stop').hidden,{},{timeout:20000});
 };
 const splice=(before,block,fragment)=>Array.from(before).slice(0,block.start).join('')+fragment+Array.from(before).slice(block.end).join('');
 await page.waitForFunction(()=>document.querySelectorAll('.artifact').length===1);
 assert.equal((await read('/api/bootstrap')).database_version,5);
 await materialsPanel(page,true);await page.locator('.source input').check();await materialsPanel(page,false);
 const originalBlock=await select(original.id,'Change this block.');
 await compose('Retained before upgrade');await page.locator('#send').click();
 assert.match(await page.locator('#notice').textContent(),/upgrade|enable/i);
 assert.equal((await read('/api/bootstrap')).database_version,5);
 const upgraded=page.waitForResponse(r=>r.url().endsWith('/api/report-upgrade') && r.request().method()==='POST');
 await page.locator('#report-upgrade').click();const upgrade=await (await upgraded).json();assert.equal(upgrade.database_version,6);
 const upgradeBytes=await fs.readFile(path.join(fixtureRoot,'workspace',upgrade.backup));assert.equal(hash(upgradeBytes),upgrade.sha256);
 assert.deepEqual(upgradeBytes,await fs.readFile(path.join(fixtureRoot,'baseline.json')));checks.push('deliberate v5 verified-backup upgrade preserves draft and target');
 assert.equal(await page.locator('#prompt').inputValue(),'Retained before upgrade');
 await page.reload();await page.locator('#report-target').waitFor({state:'visible'});assert.equal(await page.locator('#report-target-text').textContent(),originalBlock.text);
 assert.equal(await page.locator('#consent').isChecked(),false);checks.push('reload retains exact selected identity and raw original text without sending');
 const cliArgs=['report','revise','--conversation',cid,'--version',original.id,'--block',originalBlock.id,'--prompt','CLI targeted','--request-id','target-cli'];
 const firstRun=send(cliArgs);assert.equal(firstRun.reply,'CLI replacement 周报 [S1].\r\n');receipts.push(firstRun);
 const first=await artifact(show().artifacts[0].id);result.versions.push(first.id);
 assert.equal(first.content,splice(original.content,originalBlock,firstRun.reply));assert.notEqual(first.content,firstRun.reply);assert.deepEqual(first.sources,original.sources);
 assert.deepEqual(await artifact(original.id),original);checks.push('actual CLI targeted fragment creates immutable report with exact untouched CRLF Unicode citations');
 await page.reload();await page.locator('#report-target').waitFor({state:'visible'});await compose('Do not silently rewrite report');
 const refusedPosts=[];const watchRequest=r=>{if(r.method()==='POST' && /\/(preview|runs|confirmed)$/.test(r.url()))refusedPosts.push(r.url());};page.on('request',watchRequest);
 await page.locator('#send').click();assert.match(await page.locator('#notice').textContent(),/stale|latest/i);page.off('request',watchRequest);assert.deepEqual(refusedPosts,[]);
 assert.ok((await page.locator('#report-target-meta').textContent()).includes(original.id));await page.locator('#leave-report-target').click();
 const firstBlock=await select(first.id,'CLI replacement');
 await page.reload();await page.locator('#report-target').waitFor({state:'visible'});assert.equal(await page.locator('#report-target-text').textContent(),firstBlock.text);
 await materialsPanel(page,true);assert.equal(await page.locator('.source input').isChecked(),true);await materialsPanel(page,false);
 checks.push('stale restored target refuses without POST and explicit leave preserves selected source');
 let originalWire,originalConfirmation,dropped=false;
 await page.route('**/api/conversations/'+cid+'/confirmed',async route=>{
  if(dropped){await route.continue();return;}
  dropped=true;const body=route.request().postDataJSON();originalWire=body.message;originalConfirmation=body.confirmation;
  await route.fetch({maxRetries:0});await route.abort('failed');
 });
 const envelope=await preview('Browser targeted');assert.equal(envelope.report_target.descriptor.version_id,first.id);
 await page.locator('#send').click();await page.getByRole('button',{name:'Recover request',exact:true}).waitFor();
 assert.equal(originalWire.report_target.block_id,firstBlock.id);
 await page.reload();await page.getByRole('button',{name:'Recover request',exact:true}).waitFor();
 assert.equal(await page.locator('#prompt').inputValue(),'Browser targeted');
 await page.getByRole('button',{name:'Recover request',exact:true}).click();await waitFinished();await page.unroute('**/api/conversations/'+cid+'/confirmed');
 const second=await artifact(show().artifacts[0].id);result.versions.push(second.id);
 const secondRun=cli(['runs','show','--run',second.run_id]);receipts.push(secondRun);
 assert.equal(secondRun.reply,'Browser replacement 🙂 [S1].\r\n');assert.equal(second.content,splice(first.content,firstBlock,secondRun.reply));assert.deepEqual(second.sources,first.sources);
 const normalizedWire={...originalWire};delete normalizedWire.consent;delete normalizedWire.request_id;assert.deepEqual(secondRun.request.wire,normalizedWire);assert.equal(secondRun.request_id,originalWire.request_id);assert.notEqual(second.content,secondRun.reply);assert.deepEqual(await artifact(first.id),first);
 await materialsPanel(page,false);await page.waitForFunction(()=>document.getElementById('messages').textContent.includes('Replacement text · one selected block'));
 const responseText=await page.locator('#messages').textContent();assert.ok(responseText.includes(secondRun.reply.trim()));
 checks.push('actual browser confirmed target response loss and reload recover the original wire without resending provider');
 // A new preview cannot reuse consent after draft or model changes; backend confirms the context hash.
 await select(second.id,'Browser replacement');await preview('Target failure');await compose('Changed target instructions');
 assert.equal(await page.locator('#consent').isChecked(),false);await preview('Target failure');await page.locator('#send').click();await waitFinished();
 const failure=cli(['runs','show','--run',show().runs[0].id]);receipts.push(failure);assert.equal(failure.status,'failed');assert.equal(show().artifacts.length,3);
 await materialsPanel(page,false);await page.getByRole('button',{name:'Review & retry',exact:true}).click();
 assert.ok((await page.locator('#report-target-meta').textContent()).includes(second.id));assert.equal(await page.locator('#consent').isChecked(),false);
 await preview('Target cancel');await page.locator('#send').click();
 for(let i=0;i<100;i++){if(await fs.stat(path.join(fixtureRoot,'cancel.started')).then(()=>true,()=>false))break;await page.waitForTimeout(30);}
 assert.ok(await fs.stat(path.join(fixtureRoot,'cancel.started')).then(()=>true,()=>false));
 const cancelId=show().runs[0].id;await page.locator('#stop').click();await fs.writeFile(path.join(fixtureRoot,'cancel.release'),'release');await waitFinished();
 const cancelled=cli(['runs','show','--run',cancelId]);receipts.push(cancelled);assert.equal(cancelled.status,'cancelled');assert.equal(show().artifacts.length,3);
 assert.equal(show().messages.length,6);checks.push('actual provider failure and cancellation retain latest report and retry original target with consent cleared');
 for(const saved of [original,first,second]){
  const model=inspect(saved.id);assert.equal(model.blocks.map(b=>b.text).join(''),saved.content);assert.equal(model.content_sha256,hash(saved.content));
  await materialsPanel(page,true);const index=show().artifacts.findIndex(a=>a.id===saved.id);
  for(const [label,format] of [['Markdown','md'],['Word','docx']]){
   const downloadEvent=page.waitForEvent('download');await card(index).getByRole('button',{name:label,exact:true}).click();const download=await downloadEvent;
   const browserFile=path.join(output,saved.id+'-browser.'+format),cliFile=path.join(output,saved.id+'-cli.'+format);await download.saveAs(browserFile);
   const exported=cli(['export','--conversation',cid,'--version',saved.id,'--format',format,'--out',cliFile]);assert.equal(exported.version,saved.id);
   const browserBytes=await fs.readFile(browserFile),cliBytes=await fs.readFile(cliFile);
   if(format==='md'){assert.deepEqual(browserBytes,cliBytes);assert.ok(browserBytes.toString('utf8').endsWith(saved.content));}
   else execFileSync(python,['-c',"import sys,zipfile; a=zipfile.ZipFile(sys.argv[1]);b=zipfile.ZipFile(sys.argv[2]);assert a.namelist()==b.namelist();assert all(a.read(n)==b.read(n) for n in a.namelist())",browserFile,cliFile],{cwd:root,timeout:15000});
   exports.push({version_id:saved.id,format,browser_sha256:hash(browserBytes),cli_sha256:hash(cliBytes),bytes:browserBytes.length});
  }
 }
 checks.push('three exact versions inspected and six real browser downloads cross-check live CLI exports');
 await materialsPanel(page,false);await page.locator('#archive').click();await materialsPanel(page,true);
 await card(0).getByRole('button',{name:'Preview',exact:true}).click();await page.locator('#report-document-open').click();await page.locator('#report-document').waitFor();
 assert.equal(await page.locator('.report-target-action:enabled').count(),0);await page.locator('#close-preview').click();await materialsPanel(page,false);
 await page.locator('#archive').click();
 const backupFile=path.join(output,'target-backup.json'),restored=path.join(output,'restored');cli(['backup','--out',backupFile]);cli(['restore','--from',backupFile],restored);
 assert.deepEqual(cli(['report','inspect','--conversation',cid,'--version',second.id],restored),inspect(second.id));checks.push('archive remains read only and v6 backup restores exact report identity in a new directory');
 const metrics=[];
 await materialsPanel(page,false);await page.getByRole('button',{name:'Review & retry',exact:true}).click();
 for(const width of [320,390]){await page.setViewportSize({width,height:860});const m=await page.evaluate(()=>({width:innerWidth,document:document.documentElement.scrollWidth,target:document.getElementById('report-target').getBoundingClientRect().toJSON(),pre:document.getElementById('report-target-text').getBoundingClientRect().toJSON()}));assert.ok(m.document<=width+1);assert.ok(m.pre.x>=0 && m.pre.right<=width+1);metrics.push(m);}
 result.phone_metrics=metrics;result.original_wire=originalWire;result.original_confirmation=originalConfirmation;
 await fs.writeFile(path.join(output,'target-records.json'),JSON.stringify({original,first,second,firstRun,secondRun,failure,cancelled,upgrade},null,2));
 await save();return result;
}

async function writingBriefAcceptance(page,cli,send,fixtureRoot) {
 const choices=['email','weekly-report','meeting-minutes','project-report','proposal'],checks=[];
 const brief='Write in English using the selected evidence. Mark missing owner and date.';
 const sourceFile=path.join(output,'writing-evidence.md');await fs.writeFile(sourceFile,'Completed 12 customer follow-ups. Owner and date are missing.');
 const prepared=[],receipts=[];
 for(const choice of choices){
  await materialsPanel(page,false);await page.locator('#new-chat').click();
  await page.locator('#upload').setInputFiles(sourceFile);await page.locator('.source input').waitFor();
  await materialsPanel(page,false);await page.locator('#prompt').fill(brief);
  await page.locator('#writing-open').click();await page.locator('#writing-dialog').waitFor({state:'visible'});
  assert.equal(await page.locator('#writing-template option').count(),5);
  await page.locator('#writing-template').selectOption(choice);await page.locator('#writing-audience').fill('Team leads');
  await page.locator('#writing-tone').selectOption('concise');
  const expected=await page.evaluate(async fields=>{
   const csrf=(await(await fetch('/api/bootstrap')).json()).csrf;
   const response=await fetch('/api/writing-briefs',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(fields)});
   if(!response.ok)throw new Error('Writing composer failed '+response.status);return (await response.json()).prompt;
  },{template:choice,audience:'Team leads',tone:'concise',brief});
  if(choice==='email'){
   for(const width of [320,390]){
    await page.setViewportSize({width,height:844});
    const box=await page.locator('#writing-dialog').boundingBox();assert.ok(box.x>=0&&box.x+box.width<=width);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    await page.screenshot({path:path.join(output,'writing-dialog-'+width+'.png')});
   }
   await page.setViewportSize({width:1440,height:1000});
  }
  await page.locator('#writing-apply').click();await page.locator('#writing-dialog').waitFor({state:'hidden'});
  assert.equal(await page.locator('#prompt').inputValue(),expected);assert.equal(await page.locator('#consent').isChecked(),false);
  await page.reload();await page.waitForFunction(()=>!document.getElementById('prompt').disabled);
  assert.equal(await page.locator('#prompt').inputValue(),expected);assert.equal(await page.locator('#consent').isChecked(),false);
  await page.locator('#preview-request').click();await page.locator('#context-preview').waitFor({state:'visible'});
  const payload=JSON.parse(await page.locator('#context-payload').textContent());
  assert.equal(JSON.parse(payload.messages.at(-1).content.split('\n').slice(1).join('\n')).request,expected);
  await page.locator('#close-context-preview').click();await page.locator('#consent').check();await page.locator('#send').click();
  await page.waitForFunction(()=>document.querySelectorAll('.artifact').length===1&&!document.getElementById('prompt').disabled);
  const c={id:await page.evaluate(()=>current.id)};
  let snapshot=cli(['conversations','show','--conversation',c.id]);const first=snapshot.artifacts[0].id;
  assert.equal(snapshot.messages[0].content,expected);assert.equal(snapshot.sources.length,1);
  const versions=[first];
  for(let round=1;round<=2;round++){
   const r=send(['report','revise','--conversation',c.id,'--version',versions.at(-1),'--prompt','Revision '+round+': retain evidence and unresolved facts.','--request-id','writing-'+choice+'-'+round]);
   receipts.push(r.id);snapshot=cli(['conversations','show','--conversation',c.id]);versions.push(snapshot.artifacts[0].id);
  }
  assert.equal(snapshot.artifacts.length,3);
  for(const version of versions){
   const destination=path.join(output,choice+'-'+version+'.md');cli(['export','--conversation',c.id,'--version',version,'--format','md','--out',destination]);
   assert.ok((await fs.readFile(destination,'utf8')).includes(version));
  }
  prepared.push({template:choice,conversation:c.id,prompt:expected,versions});checks.push(choice+': browser compose/refresh/preview/send, two CLI revisions and three historical exports');
  await page.reload();await page.waitForFunction(()=>!document.getElementById('prompt').disabled);
  assert.equal(await page.locator('#writing-open').isDisabled(),true);
 }
 return {mode:'five-writing-briefs',fixture:true,quality_claim:false,checks,prepared,receipts};
}

async function csvPreviewAcceptance(page,cli,fixtureRoot) {
 const checks=[],posts=[],c=cli(['conversations','create','--title','CSV owned fixture']);
 const file=path.join(output,'csv-preview.csv');
 await fs.writeFile(file,'\ufeffID,Team,Note\r\n001,A,"two\r\nlines"\r\n002,B,"<script>literal</script>"\r\n003,A,"=1+2"');
 const source=cli(['materials','add','--conversation',c.id,'--file',file]);
 const expected=cli(['csv','preview','--conversation',c.id,'--source',source.id]);
 const before=cli(['conversations','show','--conversation',c.id]);
 page.on('request',request=>{if(request.method()==='POST')posts.push(new URL(request.url()).pathname);});
 await page.reload();await page.getByRole('button',{name:c.title,exact:true}).click();
 await materialsPanel(page,true);await page.getByRole('button',{name:'Preview CSV table csv-preview.csv',exact:true}).click();
 await page.waitForFunction(()=>document.querySelectorAll('#csv-table tbody tr').length===3);
 assert.equal(await page.locator('#csv-table tbody tr').first().locator('td').first().textContent(),'001');
 assert.equal(await page.locator('#csv-table tbody tr').first().locator('td').last().textContent(),'two\r\nlines');
 assert.equal(await page.locator('#csv-table script').count(),0);
 assert.ok((await page.locator('#csv-meta').textContent()).includes(expected.source.sha256));
 checks.push('browser and CLI exact immutable source, BOM, text values, quoted newline and inert formula/script text');
 await page.locator('#csv-columns').fill('2,0');await page.locator('#csv-start').fill('2');await page.locator('#csv-end').fill('3');
 await page.locator('#csv-apply').click();await page.waitForFunction(()=>document.querySelectorAll('#csv-table tbody tr').length===2);
 const selected=cli(['csv','preview','--conversation',c.id,'--source',source.id,'--source-sha256',source.sha256,
  '--column','2','--column','0','--row-start','2','--row-end','3']);
 const values=await page.locator('#csv-table tbody tr').evaluateAll(rows=>rows.map(r=>[...r.querySelectorAll('td')].map(c=>c.textContent)));
 assert.deepEqual(values,selected.rows.map(r=>r.values));
 assert.deepEqual(await page.locator('#csv-table tbody th').allTextContents(),['3','4']);
 checks.push('explicit reordered columns and row range match CLI; original logical row numbers retained');
 for(const width of [320,390,1440]){
  await page.setViewportSize({width,height:844});
  const metrics=await page.locator('#csv-dialog').evaluate(e=>({client:e.clientWidth,scroll:e.scrollWidth}));
  assert.ok(metrics.scroll<=metrics.client+1,'CSV dialog must contain the scrollable table '+JSON.stringify(metrics));
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
 }
 await page.locator('#csv-close').focus();await page.keyboard.press('Escape');
 await page.locator('#csv-dialog').waitFor({state:'hidden',timeout:2500});
 await page.keyboard.press('Escape');await page.locator('#materials-panel').waitFor({state:'hidden',timeout:2500});
 await page.waitForFunction(()=>document.getElementById('sidebar-panel').open);
 await materialsPanel(page,true);
 checks.push('320/390/1440 widths; nested Escape after resizing and navigation resynchronization');
 await page.getByRole('button',{name:'Preview CSV table csv-preview.csv',exact:true}).click();
 await page.waitForFunction(()=>document.querySelectorAll('#csv-table tbody tr').length===3);
 assert.equal(await page.locator('#csv-columns').inputValue(),'0,1,2');
 await page.setViewportSize({width:320,height:844});await page.locator('#csv-close').click();
 await page.keyboard.press('Escape');await page.locator('#materials-panel').waitFor({state:'hidden',timeout:2500});
 await page.waitForFunction(()=>!document.getElementById('sidebar-panel').open);
 await page.reload();
 await page.waitForFunction(()=>!document.getElementById('prompt').disabled);
 await materialsPanel(page,true);await page.getByRole('button',{name:'Preview CSV table csv-preview.csv',exact:true}).click();
 await page.waitForFunction(()=>document.querySelectorAll('#csv-table tbody tr').length===3);
 assert.ok((await page.locator('#csv-meta').textContent()).includes(source.sha256));
 assert.deepEqual(cli(['conversations','show','--conversation',c.id]),before);
 assert.deepEqual(posts,['/api/conversations/'+c.id+'/sources/'+source.id+'/csv']);
 checks.push('close and reload discard temporary selection; no source, run, draft or provider write');
 return {checks,conversation:c.id,source_id:source.id,source_sha256:source.sha256,posts};
}

async function browserAcceptance() {
 const composerOnly=process.env.OFFICE_COMPOSER_ONLY==='1';
 const layoutOnly=process.env.OFFICE_LAYOUT_ONLY==='1';
 const reviewOnly=process.env.OFFICE_LAYOUT_REVIEW_ONLY==='1';
 const usabilityOnly=process.env.OFFICE_USABILITY_ONLY==='1';
 const remainingOnly=process.env.OFFICE_REMAINING_ONLY==='1';
 const reverseOnly=process.env.OFFICE_REVERSE_EXPORT_ONLY==='1';
 const previewOnly=process.env.OFFICE_REPORT_PREVIEW_ONLY==='1';
 const documentOnly=process.env.OFFICE_REPORT_DOCUMENT_ONLY==='1';
 const docxOnly=process.env.OFFICE_DOCX_STRUCTURE_ONLY==='1';
 const targetOnly=process.env.OFFICE_REPORT_TARGET_ONLY==='1';
 const writingOnly=process.env.OFFICE_WRITING_ONLY==='1';
 const factReviewOnly=process.env.OFFICE_FACT_REVIEW_ONLY==='1';
 const csvOnly=process.env.OFFICE_CSV_PREVIEW_ONLY==='1';
 const targetServer="import json,sys,threading,time\nfrom pathlib import Path\nfrom http.server import BaseHTTPRequestHandler,ThreadingHTTPServer\nfrom pocketchat.config import load_config,profile_config\nfrom pocketchat.office import OfficeWorkspace\nfrom pocketchat.office_web import create_server\nfrom pocketchat.office_backup import snapshot\nroot=Path(sys.argv[1]).resolve();root.mkdir(mode=0o700)\nclass Provider(BaseHTTPRequestHandler):\n def log_message(self,*args): pass\n def do_POST(self):\n  data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))\n  provider.requests.append(data)\n  envelope=json.loads(data['messages'][-1]['content'].split('\\n',1)[1]);prompt=envelope['request']\n  if prompt=='Target cancel':\n   (root/'cancel.started').touch()\n   deadline=time.monotonic()+12\n   while not (root/'cancel.release').exists() and time.monotonic()<deadline: time.sleep(.02)\n  if prompt=='Target failure':\n   self.send_response(500);self.send_header('Content-Length','0');self.end_headers();return\n  fragments={'CLI targeted':'CLI replacement \u5468\u62a5 [S1].\\r\\n','Browser targeted':'Browser replacement \ud83d\ude42 [S1].\\r\\n','Target cancel':'Cancelled fragment [S1].\\r\\n'}\n  if prompt not in fragments: raise AssertionError('Unexpected provider call: '+prompt)\n  text=fragments[prompt]\n  body=json.dumps({'choices':[{'message':{'role':'assistant','content':text},'finish_reason':'stop'}],'model':'offline-fixture','usage':{'prompt_tokens':50,'completion_tokens':8}}).encode()\n  self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers()\n  try:self.wfile.write(body)\n  except (BrokenPipeError,ConnectionResetError):pass\nprovider=ThreadingHTTPServer(('127.0.0.1',0),Provider);provider.requests=[]\nthreading.Thread(target=provider.serve_forever,daemon=True).start()\nconfig=profile_config(load_config(Path('examples/config.json')))\nconfig.update(model='offline-fixture',base_url='http://127.0.0.1:%d/v1'%provider.server_port,requires_api_key=False,timeout_seconds=15,max_context_chars=60000)\napp=OfficeWorkspace(root/'workspace',config)\ncid=app.store.create('Targeted report fixture')['id']\nsource=app.store.add_source(cid,'evidence.md','Owned evidence citation remains [S1].')\noriginal='# Original \u5468\u62a5\\r\\n\\r\\nKeep \ud83d\udc4b [S1].\\r\\n\\r\\nChange this block.\\r\\n\\r\\nKeep final citation [S1].\\r\\n'\npayload=dict(prompt='Seed report',intent='report',source_ids=[source['id']],revision_id=None)\npayload['wire']=dict(payload)\nrun=app.store.begin(cid,'target-seed',payload);app.store.finish(run['id'],'completed',original,None)\naid=app.store.get(cid)['artifacts'][0]['id']\n(root/'seeded.json').write_text(json.dumps(dict(conversation_id=cid,source_id=source['id'],artifact=app.store.artifact(cid,aid))))\n(root/'baseline.json').write_bytes(snapshot(app.store))\nserver=create_server(app)\nprint(json.dumps(dict(origin=server.origin,token=server.bootstrap_token,fixture=True)),flush=True)\ntry:server.serve_forever(poll_interval=.01)\nexcept KeyboardInterrupt:pass\nfinally:\n server.server_close();app.close();provider.shutdown();provider.server_close()\n (root/'provider-requests.json').write_text(json.dumps(provider.requests,indent=2))\n";
 const {chromium} = require('playwright');
 if (!output) throw new Error('Set OFFICE_OUTPUT to an existing private evidence directory.');
 const fixtureRoot = path.join(output, 'fixture');
 // This fixture owns real records/server but never starts or calls a provider.
 const docxServer=[
  'import json,sys',
  'from pathlib import Path',
  'from pocketchat.office import OfficeWorkspace',
  'from pocketchat.office_backup import snapshot',
  'from pocketchat.office_web import create_server',
  'from tests.test_office_docx_delivery import NoProvider,seed_docx_store',
  'root=Path(sys.argv[1]).resolve(); root.mkdir(mode=0o700)',
  'adapter=NoProvider()',
  "app=OfficeWorkspace(root/'workspace',dict(model='offline-fixture',base_url='http://127.0.0.1:9/v1',requires_api_key=False,provider_adapter=adapter))",
  'fixture=seed_docx_store(app.store)',
  "(root/'seeded.json').write_text(json.dumps(fixture))",
  "(root/'baseline.json').write_bytes(snapshot(app.store))",
  'server=create_server(app)',
  'print(json.dumps(dict(origin=server.origin,token=server.bootstrap_token,fixture=True)),flush=True)',
  'try:',
  ' server.serve_forever(poll_interval=0.01)',
  'except KeyboardInterrupt:',
  ' pass',
  'finally:',
  ' server.server_close(); app.close()',
  " (root/'provider-attempts.json').write_text(json.dumps(adapter.calls))",
 ].join('\n');
 const server = spawn(python, targetOnly ? ['-u','-c',targetServer,fixtureRoot] : (docxOnly || factReviewOnly || csvOnly) ? ['-u','-c',docxServer,fixtureRoot] : ['examples/office-demo.py', '--output', fixtureRoot, ...(remainingOnly || usabilityOnly || layoutOnly || reviewOnly || composerOnly || factReviewOnly ? ['--acceptance'] : [])], {cwd: root, stdio: ['ignore', 'pipe', 'pipe']});
 const serverErrors=[];server.stderr.on('data',chunk=>serverErrors.push(String(chunk)));
 let browser;
 try {
  const launch = await new Promise((resolve, reject) => {
   let buffer = '';
   const timer = setTimeout(() => reject(new Error('Fixture startup timed out.')), 10000);
   server.stdout.on('data', chunk => {buffer += chunk; if (buffer.includes('\n')) {clearTimeout(timer); resolve(JSON.parse(buffer.split('\n')[0]));}});
   server.once('error', error => {clearTimeout(timer); reject(error);});
   server.once('exit', code => {clearTimeout(timer); reject(new Error('Fixture exited: ' + code));});
  });
  const workspace = path.join(fixtureRoot, 'workspace');
  function cli(args, dataDir = workspace) {
   return JSON.parse(execFileSync(python, ['-m', 'pocketchat', 'office', '--data-dir', dataDir, '--json', ...args], {cwd: root, encoding: 'utf8', timeout: 15000})).result;
  }
  const send = args => {
   const preview = cli(args);
   assert.equal(preview.sent, false);
   const done = cli([...args, '--confirm', preview.confirmation]);
   assert.equal(done.status, 'completed');
   // The exact original confirmation recovers its receipt, never a second model call.
   assert.equal(cli([...args, '--confirm', preview.confirmation]).id, done.id);
   return done;
  };
  if (writingOnly || targetOnly || docxOnly || documentOnly || remainingOnly || reverseOnly || previewOnly || usabilityOnly || layoutOnly || reviewOnly || composerOnly || factReviewOnly || csvOnly) {
   browser = await chromium.launch({headless:true,channel:'chrome'});
   const page = await browser.newPage({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
   const errors=[];page.on('pageerror',error=>errors.push(error.message));
   if(writingOnly || targetOnly || documentOnly || docxOnly || factReviewOnly || csvOnly)await fs.writeFile(path.join(output,'runtime.json'),JSON.stringify({node:process.version,chrome:browser.version(),channel:'chrome',python},null,2));
   await page.goto(launch.origin+'/#'+launch.token);
   await page.waitForFunction(() => document.getElementById('model').textContent === 'offline-fixture');
   let result,filename;
   if(csvOnly){result=await csvPreviewAcceptance(page,cli,fixtureRoot);filename='csv-preview-result.json';}
   else if(writingOnly){result=await writingBriefAcceptance(page,cli,send,fixtureRoot);filename='writing-brief-result.json';}
   else if(targetOnly){result=await reportTargetAcceptance(page,cli,send,fixtureRoot);filename='report-target-result.json';}
   else if(docxOnly){result=await docxStructureAcceptance(page,cli,fixtureRoot);filename='docx-structure-result.json';}
   else if(documentOnly){result=await reportDocumentAcceptance(page,cli,send);filename='report-document-result.json';}
   else if(previewOnly){result=await reportPreviewAcceptance(page,cli,send);filename='report-preview-result.json';}
   else if(composerOnly){result=await composerAcceptance(page,cli,fixtureRoot);filename='composer-result.json';}
   else if(reviewOnly){result=await layoutReviewAcceptance(page);filename='layout-review-result.json';}
   else if(factReviewOnly){result=await factReviewAcceptance(page,cli,fixtureRoot);filename='fact-review-result.json';}
   else if(layoutOnly){result=await layoutAcceptance(page,cli);filename='layout-result.json';}
   else if(usabilityOnly){result=await usabilityAcceptance(page,cli);filename='usability-result.json';}
   else if(reverseOnly){result=await reverseExportAcceptance(page,cli);filename='p1-reverse-export-result.json';}
   else{result=await remainingAcceptance(page,cli,workspace,fixtureRoot);filename='p1-remaining-result.json';}
   assert.deepEqual(errors,[]);result.page_errors=errors;
   await fs.writeFile(path.join(output,filename),JSON.stringify(result,null,2));
   console.log(JSON.stringify(result));return;
  }
  const c = cli(['conversations', 'create', '--title', 'CLI to browser']);
  const ids = [];
  for (const [name, text] of [['sales.txt', 'Completed 12 customer follow-ups.'], ['next.md', 'Prepare the handover.']]) {
   const file = path.join(output, name); await fs.writeFile(file, text);
   ids.push(cli(['materials', 'add', '--conversation', c.id, '--file', file]).id);
  }
  send(['report', 'create', '--conversation', c.id, '--prompt', 'Create a report.', '--source', ids[0], '--source', ids[1], '--request-id', 'p1-cli-first']);
  const old = cli(['conversations', 'show', '--conversation', c.id]).artifacts[0].id;
  browser = await chromium.launch({headless: true, channel: 'chrome'});
  const page = await browser.newPage({viewport: {width: 1440, height: 1000}, reducedMotion: 'reduce'});
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  await page.goto(launch.origin + '/#' + launch.token);
  await page.getByRole('button', {name: 'CLI to browser', exact: true}).first().waitFor();
  await materialsPanel(page,true);await page.locator('.artifact').waitFor();
  await materialsPanel(page,false);assert.equal(await page.locator('.source').count(), 2);
  // Existing-profile choices are shared, explicit, and never run a probe model.
  const choices = cli(['models']);
  assert.equal(choices.items.length, 2);
  await page.locator('#model-choice').selectOption('alternate');
  await page.waitForFunction(() => document.querySelector('#model').textContent === 'offline-alternate');
  assert.equal(cli(['models']).selected, 'alternate');
  assert.equal(await page.locator('#consent').isChecked(), false);
  await page.locator('#prompt').fill('Not sent after remote model change');
  await page.locator('#consent').check();
  cli(['models', '--select', 'fixture']);
  await page.locator('#send').click();
  await page.waitForFunction(() => document.querySelector('#notice').textContent.includes('Model changed in another client'));
  assert.equal(await page.locator('#consent').isChecked(), false);
  assert.equal(await page.locator('#prompt').inputValue(), 'Not sent after remote model change');
  await page.reload();await materialsPanel(page,true);await page.locator('.artifact').waitFor();
  await materialsPanel(page,false);assert.equal(await page.locator('#model-choice').inputValue(), 'fixture');

  // Unsent browser drafts survive a switch and refresh without inheriting consent.
  await page.locator('#prompt').fill('Unsent draft for CLI conversation');
  await page.locator('#consent').check();
  await materialsPanel(page,false);await page.locator('#new-chat').click();
  assert.equal(await page.locator('#prompt').inputValue(), '');
  await page.locator('#prompt').fill('Separate new conversation draft');
  await page.getByRole('button', {name: 'CLI to browser', exact: true}).first().click();
  await page.waitForFunction(() => document.querySelector('#rename').textContent === 'CLI to browser');
  assert.equal(await page.locator('#prompt').inputValue(), 'Unsent draft for CLI conversation');
  assert.equal(await page.locator('#consent').isChecked(), false);
  await page.reload();
  await materialsPanel(page,true);await page.locator('.artifact').waitFor();
  await materialsPanel(page,false);assert.equal(await page.locator('#prompt').inputValue(), 'Unsent draft for CLI conversation');
  assert.equal(await page.locator('#consent').isChecked(), false);
  await page.locator('#search').fill('budget');
  const hit = page.locator('#search-results button').first(); await hit.waitFor(); await hit.click();
  await page.waitForFunction(() => document.activeElement?.classList.contains('search-hit'));
  assert.match(await page.locator('.search-hit').innerText(), /budget/);
  await page.locator('#search').fill('');
  await page.locator('#archive').click();
  await page.waitForFunction(() => document.querySelector('#archive').textContent === 'Restore');
  assert.equal(await page.locator('#send').isDisabled(), true);
  assert.equal(cli(['conversations', 'list']).items.length, 0);
  assert.equal(cli(['conversations', 'list', '--archived']).items[0].id, c.id);
  await page.locator('#archive').click();
  await page.waitForFunction(() => document.querySelector('#archive').textContent === 'Archive');
  assert.equal(await page.locator('#prompt').inputValue(), 'Unsent draft for CLI conversation');
  assert.equal(cli(['search', '--query', 'budget']).items[0].conversation_id, c.id);

  await materialsPanel(page,true);await page.getByRole('button', {name: 'Revise', exact: true}).click();
  await page.locator('#prompt').fill('Shorten it.'); await page.locator('#consent').check(); await page.locator('#send').click();
  await page.waitForFunction(() => document.querySelectorAll('.artifact').length === 2);
  const newer = cli(['conversations', 'show', '--conversation', c.id]).artifacts[0].id;
  for (const [label, version] of [['old', old], ['new', newer]]) {
   for (const format of ['md', 'docx']) cli(['export', '--conversation', c.id, '--version', version, '--format', format, '--out', path.join(output, label + '.' + format)]);
  }
  assert.notEqual(await fs.readFile(path.join(output, 'old.md'), 'utf8'), await fs.readFile(path.join(output, 'new.md'), 'utf8'));
  // Reverse direction: browser-created conversation/report, then CLI revision.
  await materialsPanel(page,false);await page.locator('#new-chat').click();
  await page.locator('#upload').setInputFiles({name: 'browser-notes.txt', mimeType: 'text/plain', buffer: Buffer.from('Completed 12 customer follow-ups.')});
  await page.locator('.source').waitFor();
  await materialsPanel(page,false);await page.locator('#report-toggle').click(); await page.locator('#prompt').fill('Make another report.');
  await page.locator('#consent').check(); await page.locator('#send').click(); await page.locator('.artifact').waitFor();
  const reverse = cli(['conversations', 'list']).items.find(item => item.id !== c.id);
  const firstReverse = cli(['conversations', 'show', '--conversation', reverse.id]).artifacts[0].id;
  send(['report', 'revise', '--conversation', reverse.id, '--version', firstReverse, '--prompt', 'Shorten it.', '--request-id', 'p1-cli-revision']);
  await page.reload(); await page.waitForFunction(() => document.querySelectorAll('.artifact').length === 2);
  // Branching preserves original messages and excludes their later tail from new context.
  const branching=cli(['conversations','create','--title','Branch lab']);
  const original=send(['chat','--conversation',branching.id,'--prompt','Original planning question','--request-id','branch-original']);
  send(['chat','--conversation',branching.id,'--prompt','Later confidential detail','--request-id','branch-later']);
  const savedMessages=cli(['conversations','show','--conversation',branching.id]).messages;
  const staleArgs=['chat','--conversation',branching.id,'--prompt','Stale edit','--branch-from',original.id,'--request-id','branch-stale'];
  const stalePreview=cli(staleArgs);
  assert.deepEqual(stalePreview.history,[]);
  await page.reload();await page.getByRole('button',{name:'Branch lab',exact:true}).first().click();
  await page.getByRole('button',{name:'Edit question',exact:true}).first().focus();await page.keyboard.press('Enter');
  await page.waitForFunction(()=>!document.querySelector('#branch-context').hidden);
  assert.equal(await page.locator('#prompt').inputValue(),'Original planning question');
  assert.equal(await page.locator('#prompt').evaluate(e=>e===document.activeElement),true,'Edit question must restore focus after unlocking Message.');
  await page.keyboard.type(' (edited)');assert.equal(await page.locator('#prompt').inputValue(),'Original planning question (edited)');
  await page.locator('#prompt').fill('Edited planning question');await page.reload();
  await page.waitForFunction(()=>!document.querySelector('#branch-context').hidden);
  assert.equal(await page.locator('#prompt').inputValue(),'Edited planning question');
  assert.equal(await page.locator('#consent').isChecked(),false);
  await page.locator('#send').click();await page.locator('#branch-preview').waitFor();
  assert.match(await page.locator('#branch-history').textContent(),/No earlier history/);
  await page.locator('#consent').check();await page.locator('#send').click();
  await page.waitForFunction(()=>document.querySelector('.earlier-branches') && !document.querySelector('#prompt').disabled);
  const afterEdit=cli(['conversations','show','--conversation',branching.id]);
  assert.deepEqual(afterEdit.messages.slice(0,4),savedMessages);assert.equal(afterEdit.active_run_ids.length,1);
  let refused=false;try {cli([...staleArgs,'--confirm',stalePreview.confirmation]);} catch {refused=true;}assert.equal(refused,true);
  await page.locator('#search').fill('Later confidential detail');await page.locator('#search-results button').first().click();
  await page.waitForFunction(()=>document.querySelector('.earlier-branches')?.open===true);
  assert.match(await page.locator('.search-hit').innerText(),/Later confidential detail/);await page.locator('#search').fill('');
  await page.locator('#messages > .assistant').getByRole('button',{name:'Regenerate',exact:true}).focus();await page.keyboard.press('Enter');
  await page.waitForFunction(()=>!document.querySelector('#branch-context').hidden);
  assert.equal(await page.locator('#prompt').inputValue(),'Edited planning question');
  assert.equal(await page.locator('#prompt').evaluate(e=>e===document.activeElement),true,'Regenerate must restore focus after unlocking Message.');
  await page.keyboard.type(' (regenerated)');assert.equal(await page.locator('#prompt').inputValue(),'Edited planning question (regenerated)');
  await page.locator('#prompt').fill('Edited planning question');
  await page.locator('#send').click();await page.locator('#branch-preview').waitFor();
  await page.locator('#consent').check();await page.locator('#send').click();
  await page.waitForFunction(()=>document.querySelectorAll('#messages .message').length===8 && !document.querySelector('#prompt').disabled);
  const afterRegenerate=cli(['conversations','show','--conversation',branching.id]);
  assert.deepEqual(afterRegenerate.messages.slice(0,6),afterEdit.messages);assert.equal(afterRegenerate.active_run_ids.length,1);
  const nextPreview=cli(['chat','--conversation',branching.id,'--prompt','Continue new branch','--request-id','branch-next']);
  assert.equal(nextPreview.history.length,2);assert.equal(nextPreview.history[0].content,'Edited planning question');
  assert.equal(JSON.stringify(nextPreview.history).includes('Later confidential detail'),false);
  await page.screenshot({path:path.join(output,'office-branches.png'),fullPage:true});
  const backup = path.join(output, 'backup.json'); cli(['backup', '--out', backup]);
  const restored = path.join(output, 'restored'); cli(['restore', '--from', backup], restored);
  assert.deepEqual(cli(['conversations', 'show', '--conversation', c.id], restored), cli(['conversations', 'show', '--conversation', c.id]));
  await page.screenshot({path: path.join(output, 'p1-desktop.png')});
  assert.deepEqual(errors, []);
  const result = {cli_to_browser_revision: true, browser_to_cli_revision: true, two_materials: true, body_search_location: true, archive_restore: true, isolated_browser_drafts: true,
   old_and_new_md_docx: true, exact_receipt_recovery: true, live_owner_backup_and_restore: true, chat_edit_and_regenerate: true, preserved_branch_history: true, branch_draft_reload: true, stale_branch_confirmation_refused: true, page_errors: errors};
  await fs.writeFile(path.join(output, 'p1-browser-result.json'), JSON.stringify(result, null, 2));
  console.log(JSON.stringify(result));
 } finally {
  if (browser) await browser.close();
  if (server.exitCode === null) {server.kill('SIGINT'); await Promise.race([once(server, 'exit'), new Promise(resolve => setTimeout(resolve, 5000))]);}
  if (server.exitCode === null) {server.kill('SIGTERM'); await once(server, 'exit');}
  if(targetOnly || documentOnly || docxOnly)await fs.writeFile(path.join(output,'fixture.stderr'),serverErrors.join(''));
  if(targetOnly && await fs.stat(path.join(fixtureRoot,'provider-requests.json')).then(()=>true,()=>false)){
   const requests=JSON.parse(await fs.readFile(path.join(fixtureRoot,'provider-requests.json'),'utf8'));
   const prompts=requests.map(r=>JSON.parse(r.messages.at(-1).content.split('\n').slice(1).join('\n')).request);
   const filename=path.join(output,'report-target-result.json'),result=await fs.readFile(filename,'utf8').then(JSON.parse,()=>null);
   if(result){assert.deepEqual(prompts,['CLI targeted','Browser targeted','Target failure','Target cancel'],'Exactly two replacement calls and two explicit failure/cancel calls.');result.provider_requests=requests.length;await fs.writeFile(filename,JSON.stringify(result,null,2));}
   console.log(JSON.stringify({mode:'report-target-provider-readback',requests:requests.length,expected:4}));
  }
  if(docxOnly){
   const attempts=JSON.parse(await fs.readFile(path.join(fixtureRoot,'provider-attempts.json'),'utf8'));
   assert.deepEqual(attempts,[],'No provider request, including synthetic setup, is allowed.');
   const filename=path.join(output,'docx-structure-result.json');
   const result=await fs.readFile(filename,'utf8').then(JSON.parse,()=>null);
   if(result){result.provider_requests=attempts.length;await fs.writeFile(filename,JSON.stringify(result,null,2));}
   console.log(JSON.stringify({mode:'docx-structure-provider-readback',requests:attempts.length,expected:0}));
  }
  if((previewOnly || documentOnly) && await fs.stat(path.join(fixtureRoot,'provider-requests.json')).then(()=>true,()=>false)){
   const requests=JSON.parse(await fs.readFile(path.join(fixtureRoot,'provider-requests.json'),'utf8'));
   assert.equal(requests.length,2,'Only the two explicit CLI setup sends may call the provider.');
   const filename=path.join(output,documentOnly?'report-document-result.json':'report-preview-result.json');
   const result=JSON.parse(await fs.readFile(filename,'utf8'));result.provider_requests=requests.length;
   await fs.writeFile(filename,JSON.stringify(result,null,2));
   console.log(JSON.stringify({mode:documentOnly?'report-document-provider-readback':'report-preview-provider-readback',requests:requests.length,expected:2}));
  }
 }
}

(process.env.OFFICE_RACE_ONLY === '1' ? raceAcceptance() : browserAcceptance())
 .catch(error => {console.error(error); process.exitCode = 1;});
