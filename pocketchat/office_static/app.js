'use strict';
const $ = id => document.getElementById(id);
let csrf = '', current = null, selected = new Set(), report = false, revision = null, activeRun = null, polling = null;
let conversations = [], lastSubmission = null, displayedModelRevision = null;
let receiptKey = '', draftPrefix = '', viewKey = '', draftReady = false, opening = false, searchSequence = 0;
let materialSequence = 0, materialsPanelSequence = 0;
let csvSequence = 0, csvOwner = null;
let csvWorkbench = null, analysisSequence = 0, analysisOwner = null;
// Schema v1 admits 32 input columns and at most eight groups adding four metrics each.
const maxCsvResultColumns = 32 + 8 * 4;
let analysisPending = null, analysisReceiptError = '', analysisReceiptChecked = '', analysisBusy = false;
let reportPreviewSequence = 0;
let reportPreviewBody = null, reportDocumentSequence = 0;
let reportReviewSequence = 0;
let projectState = null, memoryState = null, summaryState = null, contextReview = null;
let searchTimer = null, mutation = false, legacyPending = false, branchFrom = null, branchReview = null;
let renameTarget = null, renameSaving = false;
let composing = false, restoreComposerFocus = false;
let watchSequence = 0;
let databaseVersion = null, reportTarget = null, reportTargetText = '', reportTargetSequence = 0;
let reportAnalysisRefs = [], analysisReportSequence = 0;
let writingSequence = 0, writingSession = null, writingBusy = false;
const reportReceiptLabels = new Map();
// Native dialogs keep narrow-screen navigation and document controls keyboard reachable.
const narrowLayout = window.matchMedia('(max-width: 767px)');
const navigationDialogs=['materials-panel','report-preview','material-preview','writing-dialog','rename-dialog','connect','context-preview','csv-dialog','analysis-dialog'];
let navigationPending=false;
function closeNavigation() { if(narrowLayout.matches && $('sidebar-panel').open)$('sidebar-panel').close(); }
function openNavigation(search = false) {
  if(narrowLayout.matches && !$('sidebar-panel').open)$('sidebar-panel').showModal();
  for(const id of ['sidebar-toggle','search-toggle'])$(id).setAttribute('aria-expanded', String(narrowLayout.matches));
  (search ? $('search') : $('close-sidebar')).focus();
}
function syncNavigation() {
  // Reopening a nonmodal sidebar over a native modal can break its close watcher.
  // Apply breakpoint navigation only after every foreground dialog has closed.
  if(navigationDialogs.some(id=>$(id).open)){navigationPending=true;return;}
  navigationPending=false;
  const panel=$('sidebar-panel');
  if(panel.open)panel.close();
  if(!narrowLayout.matches)panel.show();
  for(const id of ['sidebar-toggle','search-toggle'])$(id).setAttribute('aria-expanded','false');
}
function documentNotice(message = '') {
  $('document-notice').textContent=message;
  if(message)$('document-notice').scrollIntoView({block:'nearest'});
}
function openMaterials() {
  documentNotice();
  if(!$('materials-panel').open){materialsPanelSequence++;$('materials-panel').showModal();}
  $('materials-toggle').setAttribute('aria-expanded','true');
}
function closeMaterials() { if($('materials-panel').open)$('materials-panel').close(); }
$('sidebar-toggle').onclick=()=>openNavigation();
$('search-toggle').onclick=()=>openNavigation(true);
$('close-sidebar').onclick=closeNavigation;
$('sidebar-panel').onclose=()=>{
  for(const id of ['sidebar-toggle','search-toggle'])$(id).setAttribute('aria-expanded','false');
};
$('materials-toggle').onclick=openMaterials;
$('close-materials').onclick=closeMaterials;
$('materials-panel').onclose=()=>{$('materials-toggle').setAttribute('aria-expanded','false');};
for(const id of ['sidebar-panel','materials-panel'])$(id).onclick=event=>{
  if(event.target!==$(id) || (id==='sidebar-panel' && !narrowLayout.matches))return;
  const box=$(id).getBoundingClientRect();
  if(event.clientX<box.left || event.clientX>box.right || event.clientY<box.top || event.clientY>box.bottom)$(id).close();
};
for(const id of ['sidebar-panel','materials-panel'])$(id).onkeydown=event=>{
  if(event.key!=='Tab' || (id==='sidebar-panel' && !narrowLayout.matches))return;
  const controls=[...$(id).querySelectorAll('button, input, textarea, select, a[href], summary, [tabindex="0"]')]
    .filter(e=>!e.disabled && e.getClientRects().length);
  const first=controls[0],last=controls[controls.length-1];
  if(event.shiftKey && document.activeElement===first){event.preventDefault();last?.focus();}
  else if(!event.shiftKey && document.activeElement===last){event.preventDefault();first?.focus();}
};
for(const id of navigationDialogs)$(id).addEventListener('close',()=>{if(navigationPending)syncNavigation();});
narrowLayout.addEventListener('change',syncNavigation);
syncNavigation();
function updateDocumentCount() {
  const count=(current?.sources.length || 0)+(current?.artifacts.length || 0)+(current?.analyses?.length || 0);
  $('document-count').textContent=String(count);$('document-count').hidden=!count;
  $('materials-toggle').setAttribute('aria-label', 'Materials & drafts'+(count ? `, ${count} items` : ''));
}
function bindWelcome() {
  const weekly=$('weekly');
  if(weekly)weekly.onclick=()=>{
    if(editingBlocked()||current?.archived)return;
    setReport(true);$('prompt').value='Create a concise weekly report from the selected material. Include progress, risks and next steps, with source references.';
    changedDraft();$('prompt').focus();
  };
  for(const b of document.querySelectorAll('[data-prompt]'))b.onclick=()=>{
    if(editingBlocked()||current?.archived)return;
    $('prompt').value=b.dataset.prompt;changedDraft();$('prompt').focus();
  };
}
function renderWelcome() {
  const welcome=node('div',undefined,'welcome'), mark=node('div','✳','welcome-mark');mark.setAttribute('aria-hidden','true');
  const suggestions=node('div',undefined,'suggestions'),write=node('button','Write something ↗'),weekly=node('button','Create a report ↗');
  write.dataset.prompt='Help me write a clear, thoughtful email.';weekly.id='weekly';suggestions.append(write,weekly);
  welcome.append(mark,node('h1','What can I help with?'),node('p','A thought, a question, a first draft.'),suggestions);
  $('messages').replaceChildren(welcome);bindWelcome();
}
function editingBlocked() { return Boolean(!draftReady || activeRun || lastSubmission || opening || mutation || legacyPending); }
const node = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
function notice(message = '') { $('notice').textContent = message; }
async function api(path, body) {
  const response = await fetch(path, {method: body === undefined ? 'GET' : 'POST', headers: body === undefined ? {} : {'Content-Type':'application/json','X-CSRF-Token':csrf}, body: body === undefined ? undefined : JSON.stringify(body)});
  const data = await response.json();
  if (!response.ok) { const e=new Error(data.error || 'Request failed.');e.status=response.status;e.requestNotAccepted=data.request_not_accepted===true;throw e; }
  return data;
}
function markdown(parent, content) {
  parent.replaceChildren();
  let list = null;
  for (const line of content.split('\n')) {
    const heading = /^(#{1,3})\s+(.+)$/.exec(line), bullet = /^[-*]\s+(.+)$/.exec(line);
    let e;
    if (bullet) { if (!list) { list = node('ul'); parent.append(list); } e = node('li'); list.append(e); }
    else { list = null; e = node(heading ? 'h' + heading[1].length : 'p'); parent.append(e); }
    const text = heading ? heading[2] : bullet ? bullet[1] : line;
    text.split('**').forEach((part, i) => e.append(node(i % 2 ? 'strong' : 'span', part)));
  }
}
function busy(value) {
  value = value || editingBlocked();
  const readOnly = value || Boolean(current?.archived);
  $('writing-open').disabled = readOnly || writingBusy || Boolean(revision || reportTarget || branchFrom);
  for(const id of ['writing-template','writing-audience','writing-tone','writing-brief','writing-apply'])$(id).disabled=writingBusy;
  const choice=$('model-choice');if(choice)choice.disabled=value;
  for (const id of ['send','upload','prompt','consent','report-toggle','leave-branch']) $(id).disabled = readOnly;
  for (const e of $('project-settings')?.querySelectorAll('button, input, textarea') || []) e.disabled = value;
  if ($('preview-request')) $('preview-request').disabled = readOnly;
  $('leave-report-target').disabled=readOnly;
  $('analysis-use-report').disabled=readOnly || !analysisOwner?.record;
  $('analysis-report-upgrade').disabled=readOnly || databaseVersion!==7;
  for(const button of $('report-analysis-selection').querySelectorAll('button'))button.disabled=readOnly;
  $('report-upgrade').disabled=readOnly || databaseVersion!==5;
  for(const button of $('report-document').querySelectorAll('.report-target-action'))button.disabled=readOnly || !canTargetVersion(button.dataset.versionId);
  $('consent').disabled=readOnly || Boolean((branchFrom && !branchReview || reportTarget || report && (reportAnalysisRefs.length || databaseVersion===8)) && !contextReview);
  const reviewBranch=Boolean(branchFrom && !branchReview && !contextReview);
  $('send').disabled=readOnly || !$('prompt').value.trim();
  $('send').textContent=reviewBranch ? 'Review branch' : '↑';
  $('send').classList.toggle('review-branch',reviewBranch);
  $('send').setAttribute('aria-label',reviewBranch ? 'Review branch' : 'Send message');
  $('send').title=reviewBranch ? 'Review branch' : 'Send message (Enter)';
  $('send').hidden=Boolean(activeRun);
  $('messages').setAttribute('aria-busy',String(Boolean(activeRun)));
  $('stop').hidden = !value || !activeRun; $('new-chat').disabled = value;
  $('archive').disabled = value; $('rename').disabled = readOnly;
  for (const button of document.querySelectorAll('[data-branch-run]')) button.disabled = readOnly;
  for (const input of $('sources').querySelectorAll('input')) input.disabled = readOnly;
  for (const button of $('sources').querySelectorAll('.source-view')) button.disabled = opening;
  for (const button of $('artifacts').querySelectorAll('.report-preview-action')) button.disabled = opening;
  for (const button of $('analyses').querySelectorAll('button')) button.disabled = opening;
  for (const button of $('analyses').querySelectorAll('.analysis-report-select')) button.disabled = readOnly;
  const weekly = $('weekly'); if(weekly)weekly.disabled = readOnly;
  for (const button of document.querySelectorAll('[data-prompt]')) button.disabled = readOnly;
  resizePrompt();
}
function resizePrompt() {
  const prompt=$('prompt');
  prompt.style.height='auto';
  prompt.style.height=prompt.scrollHeight+'px';
}
function focusComposer() {
  const focused=document.activeElement;
  if(restoreComposerFocus && (!focused || focused.tagName==='BODY' || [$('prompt'),$('send'),$('stop'),$('consent')].includes(focused)))$('prompt').focus();
  restoreComposerFocus=false;
}
function draftValue() { return {prompt:$('prompt').value, report, revision, sources:[...selected], branch_from:branchFrom, ...(reportAnalysisRefs.length ? {analysis_refs:reportAnalysisRefs} : {}), ...(reportTarget ? {report_target:reportTarget,report_target_text:reportTargetText} : {})}; }
function saveDraft() {
  if (!draftPrefix || !draftReady) return false;
  try { sessionStorage.setItem(draftPrefix + (current?.id || 'new'), JSON.stringify(draftValue())); return true; }
  catch { notice('Draft could not be saved in this browser. Copy it before leaving.'); return false; }
}
function restoreDraft() {
  closeAnalysis();
  closeWriting();
  closeMaterial();
  closeReportPreview();
  contextReview=null;summaryState=null;
  if($('context-preview').open)$('context-preview').close();
  $('context-payload').textContent='';$('context-manifest').textContent='';$('context-analyses').replaceChildren();
  if($('summary-originals'))$('summary-originals').replaceChildren();
  if($('summary-content'))$('summary-content').value='';
  if($('summary-accept'))$('summary-accept').checked=false;
  let draft = null;
  try { draft = JSON.parse(sessionStorage.getItem(draftPrefix + (current?.id || 'new')) || 'null'); }
  catch { notice('Saved draft could not be read; no message was sent.'); }
  if (!draft || typeof draft.prompt !== 'string' ||
      typeof draft.report !== 'boolean' || !Array.isArray(draft.sources)) draft = {prompt:'',report:false,revision:null,sources:[]};
  $('prompt').value = draft.prompt;
  selected = new Set(draft.sources.filter(id => current?.sources.some(source => source.id === id)));
  reportAnalysisRefs=Array.isArray(draft.analysis_refs) ? draft.analysis_refs : [];
  setReport(draft.report, current?.artifacts.some(a => a.id === draft.revision) ? draft.revision : null);
  setBranch(typeof draft.branch_from === 'string' && current?.chat_run_ids?.includes(draft.branch_from) ? draft.branch_from : null);
  reportTarget=draft.report_target || null;reportTargetText=typeof draft.report_target_text==='string' ? draft.report_target_text : '';
  if(reportTarget){report=true;revision=reportTarget.version_id;branchFrom=null;}
  reportTargetSequence++;renderReportTarget();renderReportAnalyses();
  $('consent').checked = false; draftReady = true;
  try { sessionStorage.setItem(viewKey, current?.id || 'new'); } catch { /* Draft save reports unavailable storage. */ }
}
function changedDraft() { analysisReportSequence++;contextReview=null; if($('context-preview').open)$('context-preview').close(); $('context-payload').textContent='';$('context-manifest').textContent='';$('context-analyses').replaceChildren(); $('consent').checked = false; $('composer').classList.remove('needs-consent'); branchReview=null; $('branch-preview').hidden=true; renderReportAnalyses();const saved=saveDraft(); busy(false); return saved; }
function writingAllowed() { return !editingBlocked() && !current?.archived && !revision && !reportTarget && !branchFrom; }
function writingKey() { return JSON.stringify([current?.id || null,draftValue()]); }
function writingFields() { return {template:$('writing-template').value,audience:$('writing-audience').value,tone:$('writing-tone').value,brief:$('writing-brief').value}; }
function closeWriting() {
  writingSequence++;writingSession=null;writingBusy=false;
  if($('writing-dialog').open)$('writing-dialog').close();
  busy(false);
}
$('writing-open').onclick=async()=>{
  if(!writingAllowed() || writingBusy)return;
  const sequence=++writingSequence,key=writingKey();writingBusy=true;busy(false);
  try{
    const catalog=await api('/api/writing-briefs');
    if(sequence!==writingSequence || key!==writingKey() || !writingAllowed())return;
    $('writing-template').replaceChildren(...catalog.templates.map(item=>{const option=node('option',item.title);option.value=item.id;option.dataset.outline=item.sections.join(' · ');return option;}));
    $('writing-tone').replaceChildren(...catalog.tones.map(tone=>{const option=node('option',tone);option.value=tone;return option;}));
    $('writing-template').value=catalog.templates[0].id;$('writing-tone').value='neutral';
    $('writing-audience').value='General reader';$('writing-brief').value=$('prompt').value;
    $('writing-outline').textContent=catalog.templates[0].sections.join(' · ');$('writing-status').textContent='';
    writingSession={key};$('writing-dialog').showModal();$('writing-template').focus();
  }catch(e){if(sequence===writingSequence)notice(e.message);}
  finally{if(sequence===writingSequence){writingBusy=false;busy(false);}}
};
$('writing-template').onchange=()=>{
  const option=[...$('writing-template').children].find(item=>item.value===$('writing-template').value);
  $('writing-outline').textContent=option?.dataset.outline || '';
};
$('writing-close').onclick=closeWriting;
$('writing-dialog').oncancel=()=>{closeWriting();};
$('writing-apply').onclick=async()=>{
  if(!writingAllowed() || writingBusy || !writingSession || !$('writing-dialog').open)return;
  if(writingSession.key!==writingKey()){$('writing-status').textContent='Draft changed. Close and reopen the writing brief.';return;}
  const sequence=++writingSequence,key=writingKey(),fields=writingFields();writingBusy=true;busy(false);
  $('writing-status').textContent='Preparing editable writing brief…';
  try{
    const result=await api('/api/writing-briefs',fields);
    if(sequence!==writingSequence || !$('writing-dialog').open)return;
    if(key!==writingKey() || JSON.stringify(fields)!==JSON.stringify(writingFields()) || !writingAllowed()){
      $('writing-status').textContent='Draft changed. Close and reopen the writing brief.';return;
    }
    $('prompt').value=result.prompt;setReport(true);const saved=changedDraft();closeWriting();
    notice(saved ? 'Writing brief prepared. Edit it, preview the request, then confirm before sending.' : 'This writing brief could not be saved. Copy it before refreshing or leaving.');$('prompt').focus();
  }catch(e){if(sequence===writingSequence)$('writing-status').textContent=e.message;}
  finally{if(sequence===writingSequence){writingBusy=false;busy(false);}}
};
async function searchMessages({throwOnError = false} = {}) {
  const sequence = ++searchSequence, query = $('search').value.trim();
  $('search-results').replaceChildren(); renderList();
  if (!query) return;
  try {
    const result = await api('/api/search', {query, archived:$('show-archived').checked});
    if (sequence !== searchSequence) return;
    $('search-results').append(node('p', result.truncated ? 'First 100 message matches' : `${result.items.length} message matches`, 'muted'));
    for (const hit of result.items) {
      const button = node('button', undefined, 'search-result');
      button.append(node('strong', hit.title), node('small', hit.excerpt));
      button.onclick = async () => { try {
        await openConversation(hit.conversation_id);
        const message = $('messages').querySelector(`[data-message-id="${hit.message_id}"]`);
        if (!message) throw new Error('The matching message is not available. Search again.');
        for (const old of $('messages').querySelectorAll('.search-hit')) old.classList.remove('search-hit');
        const earlier=message.closest?.('details');if(earlier)earlier.open=true;
        message.classList.add('search-hit'); message.focus(); message.scrollIntoView({block:'center'});
      } catch(e) { notice(e.message); } };
      $('search-results').append(button);
    }
  } catch(e) { if (sequence === searchSequence) { if(throwOnError)throw e; notice(e.message); } }
}
function setReport(value, old = null) { reportTarget=null;reportTargetText='';reportTargetSequence++;renderReportTarget();if(value)setBranch(null); report = value; revision = old; $('report-toggle').setAttribute('aria-pressed', String(value)); $('revision-label').textContent = old ? 'Revising version ' + ((current?.artifacts.length || 0) - (current?.artifacts.findIndex(a=>a.id===old) ?? 0)) : ''; $('prompt').placeholder = value ? 'What should this report cover?' : 'Ask anything'; }
function setBranch(rid) {
  branchFrom=rid;branchReview=null;$('branch-preview').hidden=true;
  $('branch-context').hidden=!rid;
  $('branch-label').textContent=rid ? 'New branch from this turn. Review its exact history below before sending; old replies stay saved.' : '';
}
async function startBranch(rid) {
  if(editingBlocked() || !current || current.archived)return;
  const cid=current.id;mutation=true;busy(true);
  try {
    const run=await api('/api/runs/'+rid);
    if(current?.id!==cid || run.conversation_id!==cid || run.status!=='completed' || run.request.intent!=='chat')throw new Error('Choose a completed chat turn in this conversation.');
    const wire=run.request.wire || run.request;
    $('prompt').value=wire.prompt;selected=new Set(wire.source_ids);setReport(false);setBranch(rid);
    changedDraft();renderConversation(current);notice('Edit the question, or send it unchanged to regenerate. Review and confirm before sending.');
  } finally {mutation=false;busy(false);$('prompt').focus();}
}
$('leave-branch').onclick=()=>{if(editingBlocked())return;setBranch(null);changedDraft();notice('Continuing the current branch. Draft text retained.');};
async function refreshList() {
  conversations = (await api('/api/conversations' + ($('show-archived').checked ? '/archived' : ''))).items;
  renderList();
}
function renderList() {
  $('conversations').replaceChildren();
  for (const c of conversations.filter(c => c.title.toLowerCase().includes($('search').value.toLowerCase()))) {
    const b = node('button', c.title, current?.id === c.id ? 'active' : '');
    b.onclick = () => openConversation(c.id).then(()=>{$('prompt').focus();}).catch(e=>notice(e.message)); $('conversations').append(b);
  }
}
function renderConversation(c) {
  current = c; $('rename').textContent = c.title; $('archive').hidden=false; $('archive').textContent=c.archived?'Restore':'Archive'; renderList();
  if (c.messages.length) {
    $('messages').replaceChildren();
    const active=new Set(c.active_run_ids || c.messages.map(m=>m.run_id));
    const earlier=node('details',undefined,'earlier-branches');earlier.append(node('summary',branchFrom ? 'Saved messages · review the pending branch history before sending' : 'Saved earlier branches · not sent as current history'));
    for (const m of c.messages) {
      const section = node('section', undefined, 'message ' + m.role); section.dataset.messageId=String(m.id); section.tabIndex=-1; section.append(node('div', m.role === 'user' ? 'You' : 'PocketChat', 'role'));
      const text = node('div'); markdown(text, m.content); section.append(text);
      const savedReport=c.artifacts.find(a=>a.run_id===m.run_id);
      if(m.role==='assistant' && savedReport)labelReportResponse(c,section,m,savedReport);
      const copy = node('button','Copy','copy'); copy.onclick=async()=>{
        if(current?.id!==c.id)return;
        try{await navigator.clipboard.writeText(m.content);if(current?.id===c.id)notice('Copied.');}
        catch{if(current?.id===c.id)notice('Copy unavailable. Select the text instead.');}
      };
      section.append(copy);
      if(c.chat_run_ids?.includes(m.run_id)){
        const branch=node('button',m.role==='user'?'Edit question':'Regenerate','branch-action');branch.dataset.branchRun=m.run_id;
        branch.onclick=()=>startBranch(m.run_id).catch(e=>notice(e.message));section.append(branch);
      }
      (active.has(m.run_id) ? $('messages') : earlier).append(section);
    }
    if(c.messages.some(m=>!active.has(m.run_id)))$('messages').append(earlier);
  } else if (!$('messages').querySelector('.welcome')) { renderWelcome(); }
  $('sources').replaceChildren();
  if (!c.sources.length) $('sources').append(node('p','Add notes to give your work a starting point.','empty-note'));
  for (const s of c.sources) {
    const label = node('label',undefined,'source'), checkbox = document.createElement('input'); checkbox.type='checkbox'; checkbox.checked=selected.has(s.id);
    checkbox.onchange=()=>{if(checkbox.checked)selected.add(s.id);else selected.delete(s.id);changedDraft();};
    const detail=node('span',s.name); detail.append(node('small',`${s.bytes} bytes · ${s.sha256.slice(0,10)}`)); label.append(checkbox,detail);
    const row=node('div',undefined,'source-row'), view=node('button','View','source-view');view.type='button';
    view.setAttribute('aria-label','View saved material '+s.name);view.onclick=()=>viewMaterial(c.id,s.id);
    row.append(label,view);
    if(s.name.toLowerCase().endsWith('.csv')){
      const csv=node('button','CSV table','source-view');csv.type='button';
      csv.setAttribute('aria-label','Preview CSV table '+s.name);csv.onclick=()=>viewCsv(c.id,s.id);row.append(csv);
    }
    $('sources').append(row);
  }
  $('artifacts').replaceChildren();
  if (!c.artifacts.length) $('artifacts').append(node('p','Finished reports appear here. Earlier versions stay yours.','empty-note'));
  for (const [index,a] of c.artifacts.entries()) {
    const card=node('div',undefined,'artifact');card.append(node('strong','Report · version '+(c.artifacts.length-index)),node('small',new Date(a.created*1000).toLocaleString()));
    const actions=node('div',undefined,'artifact-actions');
    for (const [label,action] of [['Preview',()=>viewReport(c.id,a.id)],['Revise',async()=>{if(editingBlocked()||current.archived)return;setReport(true,a.id);changedDraft();closeMaterials();$('prompt').focus();}],['Word',()=>download(c.id,a.id,'docx')],['Markdown',()=>download(c.id,a.id,'md')]]) {
      const b=node('button',label);if(label==='Preview')b.className='report-preview-action';b.onclick=()=>{documentNotice();return Promise.resolve(action()).catch(e=>documentNotice(e.message));};actions.append(b);
    }card.append(actions);$('artifacts').append(card);
  }
  renderAnalyses();
  updateDocumentCount();
  $('messages').scrollTop=$('messages').scrollHeight; busy(Boolean(activeRun || lastSubmission || opening));
}
async function download(cid,aid,format) {
  const response=await fetch(`/api/conversations/${cid}/artifacts/${aid}/${format}`);
  if(!response.ok)throw new Error((await response.json()).error);
  const url=URL.createObjectURL(await response.blob()),a=node('a');a.href=url;a.download=`report-${aid.slice(0,8)}.${format}`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function closeReportPreview() {
  reportPreviewSequence++;
  reportDocumentSequence++;
  reportReviewSequence++;
  reportPreviewBody=null;
  $('report-review-open').hidden=true;
  $('report-review-open').disabled=true;
  $('report-review-open').setAttribute('aria-expanded','false');
  $('report-review-open').setAttribute('aria-busy','false');
  $('report-review').replaceChildren();
  $('report-review').hidden=true;
  $('report-review-status').textContent='';
  $('report-document-open').hidden=true;
  $('report-document-open').disabled=true;
  $('report-document-open').setAttribute('aria-expanded','false');
  $('report-document-open').setAttribute('aria-busy','false');
  $('report-document').replaceChildren();
  $('report-document').hidden=true;
  $('report-document-status').textContent='';
  const dialog=$('report-preview');
  if(dialog.open)dialog.close();
  $('preview-content').replaceChildren();
  $('report-preview-analyses').replaceChildren();
  $('report-preview-meta').textContent='';
  $('report-preview-status').textContent='';
}
async function viewReport(cid, aid) {
  if(opening || current?.id!==cid)return;
  closeReportPreview();
  const sequence=reportPreviewSequence,dialog=$('report-preview');
  const ownsView=()=>!opening && sequence===reportPreviewSequence && current?.id===cid && dialog.open;
  $('report-preview-status').textContent='Loading saved report…';
  dialog.showModal();
  try {
    const artifact=await api(`/api/conversations/${cid}/artifacts/${aid}/view`);
    if(!ownsView())return;
    if(artifact.cid!==cid || artifact.id!==aid)throw new Error('Report identity mismatch.');
    await validateAnalysisManifests(artifact.analysis_refs || [],cid);
    if(!ownsView())return;
    markdown($('preview-content'),artifact.content);
    appendReportAnalyses($('report-preview-analyses'),artifact.analysis_refs || []);
    $('report-preview-meta').textContent='Report version: '+artifact.id;
    $('report-preview-status').textContent='Saved version. Viewing does not send a request.';
    reportPreviewBody={cid,aid,predecessor:artifact.predecessor,content:artifact.content,sources:artifact.sources,analysis_refs:artifact.analysis_refs || []};
    $('report-document-open').hidden=false;
    $('report-document-open').disabled=false;
    $('report-review-open').hidden=false;
    $('report-review-open').disabled=false;
  } catch(e) {
    if(!ownsView())return;
    $('report-preview-status').textContent='Report could not be read: '+e.message;
  }
}
async function validateReportReview(model,owner) {
  const keys=['dates','owners','numbers','conclusions','requirements'];
  if(!model || model.schema_version!=='pocketchat-report-review.v1' || model.conversation_id!==owner.cid ||
    model.version_id!==owner.aid || model.content_sha256!==await sha256Text(owner.content) ||
    !Array.isArray(model.sources) || JSON.stringify(model.sources)!==JSON.stringify(owner.sources) ||
    !Array.isArray(model.materials) || model.materials.length!==model.sources.length ||
    typeof model.notice!=='string' || !Array.isArray(model.checks) || model.checks.length!==keys.length)
    throw new Error('Invalid fact review identity.');
  for(let i=0;i<keys.length;i++){
    const check=model.checks[i];
    if(!check || check.id!==keys[i] || typeof check.label!=='string' || typeof check.guidance!=='string')
      throw new Error('Invalid fact review checklist.');
  }
  for(let i=0;i<model.sources.length;i++){
    const source=model.sources[i],material=model.materials[i];
    if(!source || !material || typeof material.text!=='string' ||
      ['id','citation','name','sha256'].some(key=>typeof source[key]!=='string' || material[key]!==source[key]) ||
      await sha256Text(material.text)!==source.sha256)throw new Error('Invalid fact review material.');
  }
  if(canonicalJson(model.analysis_refs || [])!==canonicalJson(owner.analysis_refs || []))throw new Error('Invalid fact review result identities.');
  await validateReportAnalyses(model.analysis_refs || [],model.analyses || [],owner.cid);
}
function renderReportReview(model) {
  const region=$('report-review'),heading=node('h3','Fact review');heading.id='report-review-heading';
  region.replaceChildren(heading,node('p','Report version: '+model.version_id),node('p','SHA-256: '+model.content_sha256),
    node('p','Review the saved report against the original material. A checked box means you reviewed this item; it does not verify facts.'),
    node('p',model.notice));
  const boxes=[];
  const update=()=>{$('report-review-status').textContent=boxes.filter(box=>box.checked).length+' of '+boxes.length+
    ' items manually reviewed for this open version. Facts are not independently verified. Marks are temporary.';};
  for(const check of model.checks){
    const label=node('label'),box=node('input');box.type='checkbox';box.checked=false;box.id='report-review-'+check.id;
    box.setAttribute('aria-describedby',box.id+'-guidance');label.setAttribute('for',box.id);
    label.append(box,' '+check.label);const guidance=node('p',check.guidance);guidance.id=box.id+'-guidance';
    boxes.push(box);box.onchange=update;region.append(label,guidance);
  }
  region.append(node('h4','Original material for this version'));
  if(!model.materials.length)region.append(node('p','No source material is attached. Check unsupported claims and missing information before use.'));
  for(const material of model.materials){
    const details=node('details');details.append(node('summary',material.citation+' · '+material.name),
      node('p','Source ID: '+material.id+' · SHA-256: '+material.sha256),node('pre',material.text));region.append(details);
  }
  appendReportAnalyses(region,model.analysis_refs || [],model.analyses || []);
  update();
}
async function openReportReview() {
  const owner=reportPreviewBody,dialog=$('report-preview'),previewSequence=reportPreviewSequence;
  if(!owner || opening || current?.id!==owner.cid || !dialog.open)return;
  const sequence=++reportReviewSequence;
  const ownsView=()=>reportPreviewBody===owner && sequence===reportReviewSequence && previewSequence===reportPreviewSequence &&
    !opening && current?.id===owner.cid && dialog.open;
  $('report-review').replaceChildren();$('report-review').hidden=true;
  $('report-review-open').setAttribute('aria-expanded','false');$('report-review-open').setAttribute('aria-busy','true');
  $('report-review-status').textContent='Loading fact review…';
  try {
    const model=await api('/api/conversations/'+owner.cid+'/artifacts/'+owner.aid+'/review');
    if(!ownsView())return;
    await validateReportReview(model,owner);
    if(!ownsView())return;
    renderReportReview(model);$('report-review').hidden=false;
    $('report-review-open').setAttribute('aria-expanded','true');
  } catch(error) {
    if(ownsView())$('report-review-status').textContent='Fact review unavailable. Saved preview and exports remain available. Try Fact review again.';
  } finally {
    if(ownsView())$('report-review-open').setAttribute('aria-busy','false');
  }
}
$('report-review-open').onclick=openReportReview;
function canTargetVersion(aid) {
  return Boolean(current && !current.archived && current.artifacts[0]?.id===aid && !editingBlocked() &&
    !current.runs.some(r=>['running','stopping'].includes(r.status)));
}
function renderReportTarget() {
  $('report-target').hidden=!reportTarget;
  $('report-target-text').textContent=reportTargetText;
  $('report-target-meta').textContent=reportTarget ? 'Report version: '+reportTarget.version_id+' · Block: '+reportTarget.block_id+
    '\nBody SHA-256: '+reportTarget.content_sha256+'\nBlock SHA-256: '+reportTarget.block_sha256 : '';
  $('report-upgrade').hidden=!reportTarget || databaseVersion>=6;
  $('report-target-status').textContent=!reportTarget ? '' : !(databaseVersion>=6) ?
    (databaseVersion===5 ? 'Block revisions require an explicit workspace upgrade. A verified backup is saved first.' : 'First use Back up & upgrade for this legacy workspace, then enable block revisions.') :
    current?.archived || current?.artifacts[0]?.id!==reportTarget.version_id ? 'Stale or read-only target. Sending is refused; choose the latest active version or leave this target.' :
    'Only this exact block will be replaced. Preview the request, then confirm sending. Other report text stays exact.';
}
async function sha256Text(text) {
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text)))].map(b=>b.toString(16).padStart(2,'0')).join('');
}
function analysisDescriptor(record) {
  return {schema_version:'pocketchat-report-analysis-ref.v1',analysis_id:record.id,input_sha256:record.document.input_sha256,output_sha256:record.document.output_sha256};
}
function validateAnalysisDescriptors(refs) {
  const fields=['analysis_id','input_sha256','output_sha256','schema_version'];
  if(!Array.isArray(refs) || refs.length>8)throw new Error('Choose at most eight distinct saved CSV results.');
  const ids=new Set();
  for(const ref of refs){
    if(!ref || typeof ref!=='object' || JSON.stringify(Object.keys(ref).sort())!==JSON.stringify(fields) ||
      ref.schema_version!=='pocketchat-report-analysis-ref.v1' || typeof ref.analysis_id!=='string' || !/^[a-zA-Z0-9_-]{3,80}$/.test(ref.analysis_id) ||
      typeof ref.input_sha256!=='string' || !/^[a-f0-9]{64}$/.test(ref.input_sha256) ||
      typeof ref.output_sha256!=='string' || !/^[a-f0-9]{64}$/.test(ref.output_sha256) || ids.has(ref.analysis_id))
      throw new Error('Saved result reference identity is invalid. Remove it and choose the exact owned result again.');
    ids.add(ref.analysis_id);
  }
}
function renderReportAnalyses() {
  const region=$('report-analyses'),list=$('report-analysis-selection');region.hidden=!report || !reportAnalysisRefs.length;list.replaceChildren();
  for(const [index,ref] of reportAnalysisRefs.entries()){
    const item=node('li'),id=typeof ref?.analysis_id==='string' ? ref.analysis_id : '(invalid reference)';
    item.append(node('span','Saved CSV result: '+id),node('small','Input SHA-256: '+String(ref?.input_sha256 || '')+' · Output SHA-256: '+String(ref?.output_sha256 || '')));
    const remove=node('button','Remove result from draft');remove.type='button';remove.setAttribute('aria-label','Remove CSV result '+id+' from this draft');
    remove.disabled=editingBlocked() || Boolean(current?.archived);remove.onclick=()=>{if(editingBlocked() || current?.archived || reportAnalysisRefs[index]!==ref)return;reportAnalysisRefs=reportAnalysisRefs.filter((_,i)=>i!==index);changedDraft();};
    item.append(remove);list.append(item);
  }
  $('analysis-report-upgrade').hidden=databaseVersion===8;
  $('analysis-report-upgrade').disabled=editingBlocked() || Boolean(current?.archived) || databaseVersion!==7;
  let status='Review the exact request before sending. Sources and saved results together are limited to eight items and 48 KiB; inherited results are disclosed in the preview.';
  try{validateAnalysisDescriptors(reportAnalysisRefs);if(reportAnalysisRefs.some(ref=>!current?.analyses?.some(item=>item.id===ref.analysis_id)))status='A selected result is unavailable in this conversation. Remove it or restore its original workspace; sending will refuse.';}
  catch(error){status=error.message;}
  if(databaseVersion!==8)status=databaseVersion===7 ? 'Result references require an explicit workspace upgrade. A verified backup is saved first.' : 'Enable CSV calculations first, then back up and enable result references.';
  $('report-analysis-status').textContent=status;
}
async function selectAnalysisForReport(cid,aid,dialogOwner=null) {
  if(current?.id!==cid || editingBlocked() || current.archived || !current.analyses?.some(item=>item.id===aid) || !dialogOwner && !$('materials-panel').open)return;
  const sequence=++analysisReportSequence,key=JSON.stringify(draftValue()),view=analysisSequence,panel=materialsPanelSequence,
    csvView=csvSequence,reportView=reportPreviewSequence,materialView=materialSequence;
  const owns=()=>sequence===analysisReportSequence && current?.id===cid && !editingBlocked() && !current.archived &&
    key===JSON.stringify(draftValue()) && view===analysisSequence && panel===materialsPanelSequence && csvView===csvSequence &&
    reportView===reportPreviewSequence && materialView===materialSequence && (dialogOwner ? ownsAnalysis(dialogOwner) : $('materials-panel').open);
  try{
    const record=dialogOwner ? dialogOwner.record : await api('/api/conversations/'+cid+'/analyses/'+aid);
    if(!owns())return;await validateAnalysis(record,{cid,aid});if(!owns())return;
    validateAnalysisDescriptors(reportAnalysisRefs);const ref=analysisDescriptor(record),existing=reportAnalysisRefs.find(item=>item.analysis_id===aid);
    if(existing && canonicalJson(existing)!==canonicalJson(ref))throw new Error('Saved result reference digests changed. Remove it and choose the exact result again.');
    if(!existing && reportAnalysisRefs.length+selected.size>=8)throw new Error('Choose at most eight source materials and saved CSV results together.');
    const target=reportTarget,targetText=reportTargetText;setReport(true,revision);reportTarget=target;reportTargetText=targetText;renderReportTarget();
    if(!existing)reportAnalysisRefs=[...reportAnalysisRefs,ref];
    changedDraft();closeAnalysis();closeMaterials();notice('Exact saved result selected for the report. Review the request before confirming. Nothing was sent.');$('prompt').focus();
  }catch(error){if(owns())notice('Result could not be selected: '+error.message);}
}
$('analysis-use-report').onclick=()=>{const owner=analysisOwner;if(ownsAnalysis(owner))return selectAnalysisForReport(owner.cid,owner.aid,owner);};
$('analysis-report-upgrade').onclick=async()=>{
  if(editingBlocked() || current?.archived || databaseVersion!==7)return;
  mutation=true;changedDraft();busy(true);
  try{const result=await api('/api/analysis-report-upgrade',{});if(result.database_version!==8)throw new Error('Result reference upgrade was not confirmed.');databaseVersion=8;renderReportAnalyses();notice('Result references enabled. A verified pre-upgrade backup was saved. Preview again before sending.');}
  catch(error){$('report-analysis-status').textContent=error.message;}finally{mutation=false;busy(false);}
};
function descriptorFromManifest(ref) {
  return ref && {schema_version:ref.schema_version,analysis_id:ref.analysis_id,input_sha256:ref.input_sha256,output_sha256:ref.output_sha256};
}
async function validateAnalysisManifests(refs,cid) {
  if(!Array.isArray(refs))throw new Error('Report result identity mismatch.');
  validateAnalysisDescriptors(refs.map(descriptorFromManifest));const citations=new Set();
  for(const ref of refs){
    const source=ref.source,saved=current?.id===cid && current.sources.find(item=>item.id===source?.id);
    const fields=['analysis_id','chart','citation','input_sha256','output_sha256','schema_version','selection','source','steps','types'];
    if(JSON.stringify(Object.keys(ref).sort())!==JSON.stringify(fields) || !/^A[1-9][0-9]*$/.test(ref.citation) || citations.has(ref.citation) ||
      !current?.analyses?.some(item=>item.id===ref.analysis_id) || !saved || source.conversation_id!==cid || source.name!==saved.name || source.sha256!==saved.sha256 ||
      typeof source.citation!=='string' || !ref.selection || !Array.isArray(ref.selection.columns) || !ref.selection.columns.length || ref.selection.columns.length>32 ||
      !ref.selection.columns.every(value=>Number.isInteger(value) && value>=0 && value<32) || new Set(ref.selection.columns).size!==ref.selection.columns.length ||
      !Number.isInteger(ref.selection.row_start) || ref.selection.row_start<1 || !Number.isInteger(ref.selection.row_end) || ref.selection.row_end<0 || ref.selection.row_end>2000 || ref.selection.row_end<ref.selection.row_start-1 ||
      !Array.isArray(ref.types) || ref.types.length!==ref.selection.columns.length || !ref.types.every(type=>['text','decimal','date'].includes(type)) ||
      !Array.isArray(ref.steps) || ref.steps.length>8 || !ref.steps.every(step=>step && ['filter','sort','deduplicate','group'].includes(step.op)) || !Object.hasOwn(ref,'chart'))
      throw new Error('Report result identity mismatch.');
    const input={source:ref.source,selection:ref.selection,types:ref.types,steps:ref.steps,chart:ref.chart};
    if(await sha256Text(canonicalJson(input))!==ref.input_sha256)throw new Error('Report result provenance digest mismatch.');
    citations.add(ref.citation);
  }
}
async function validateReportAnalyses(refs,analyses,cid) {
  await validateAnalysisManifests(refs,cid);
  if(!Array.isArray(analyses) || analyses.length!==refs.length)throw new Error('Report result document identity mismatch.');
  for(let i=0;i<refs.length;i++){
    const ref=refs[i],item=analyses[i];
    if(!item || canonicalJson(item.reference)!==canonicalJson(ref) || !item.document)throw new Error('Report result document identity mismatch.');
    const document=item.document;await validateAnalysis({id:ref.analysis_id,conversation_id:cid,request_id:'report-reference',document},{cid,aid:ref.analysis_id});
    if(document.input_sha256!==ref.input_sha256 || document.output_sha256!==ref.output_sha256 ||
      canonicalJson(document.input)!==canonicalJson({source:ref.source,selection:ref.selection,types:ref.types,steps:ref.steps,chart:ref.chart}))
      throw new Error('Report result document identity mismatch.');
  }
}
function appendExactAnalysisTable(parent,document) {
  const table=node('table'),head=node('thead'),titles=node('tr'),body=node('tbody');table.append(node('caption','Exact immutable result · original logical source rows include the header'));
  const corner=node('th','Original source rows');corner.setAttribute('scope','col');titles.append(corner);
  document.table.headers.forEach((header,index)=>{const th=node('th',header+' · '+document.table.types[index]);th.setAttribute('scope','col');titles.append(th);});head.append(titles);table.append(head);
  for(const row of document.table.rows){const tr=node('tr'),th=node('th',row.source_rows.join(', '));th.setAttribute('scope','row');tr.append(th);for(const value of row.values)tr.append(node('td',value));body.append(tr);}table.append(body);
  const scroll=node('div',undefined,'report-analysis-table');scroll.tabIndex=0;scroll.setAttribute('role','region');scroll.setAttribute('aria-label','Exact saved CSV result table, scroll for all columns');scroll.append(table);parent.append(scroll);
}
function appendReportAnalyses(parent,refs,analyses=[],explicit=null) {
  if(!refs.length)return;
  parent.append(node('h3','Saved CSV results for this version'),node('p','Immutable result identities and exact calculation provenance. Results are retained with historical reports. Deleting referenced data is unavailable.'));
  refs.forEach((ref,index)=>{const details=node('details');details.open=true;details.append(node('summary',(explicit ? explicit.includes(ref.analysis_id) ? 'Explicitly selected' : 'Inherited' : 'Saved reference')+' · ['+ref.citation+'] '+ref.source.name),
    node('p','Result ID: '+ref.analysis_id+' · Input SHA-256: '+ref.input_sha256+' · Output SHA-256: '+ref.output_sha256),node('pre',describeAnalysisInput({source:ref.source,selection:ref.selection,types:ref.types,steps:ref.steps,chart:ref.chart})));
    if(analyses[index])appendExactAnalysisTable(details,analyses[index].document);parent.append(details);});
}
async function validateAnalysisPreview(preview,body,cid) {
  const refs=preview.analysis_refs || [],explicit=preview.explicit_analysis_ids || [];
  if(!refs.length && !body.analysis_refs?.length && preview.analysis_refs===undefined)return {refs,analyses:[],explicit};
  if(!Array.isArray(explicit) || canonicalJson(explicit)!==canonicalJson((body.analysis_refs || []).map(ref=>ref.analysis_id)))throw new Error('Report explicit result identity mismatch.');
  let envelope;try{envelope=JSON.parse(preview.message.slice(preview.message.indexOf('\n')+1));}catch{throw new Error('Exact report result envelope is unavailable. Preview again.');}
  const analyses=envelope.analysis_results || [];await validateReportAnalyses(refs,analyses,cid);
  const payload=preview.prepared_payload,messages=payload?.messages || payload?.input;
  if(envelope.request!==body.prompt || !Array.isArray(messages) || messages[messages.length-1]?.role!=='user' || messages[messages.length-1].content!==preview.message ||
    preview.context_manifest?.pending_context!==preview.message)throw new Error('Exact report provider payload identity mismatch.');
  for(const selected of body.analysis_refs || [])if(!refs.some(ref=>canonicalJson(descriptorFromManifest(ref))===canonicalJson(selected)))throw new Error('Selected result is missing from the exact request.');
  if(refs.length+(preview.source_ids || body.source_ids).length>8)throw new Error('Report material exceeds eight items.');
  return {refs,analyses,explicit};
}
async function selectReportTarget(model,block) {
  if(!canTargetVersion(model.version_id) || block.kind==='separator')return;
  const owner=reportPreviewBody,sequence=reportPreviewSequence;
  if(!owner || owner.aid!==model.version_id || !model.blocks.includes(block) || !$('report-preview').open)return;
  const digest=await sha256Text(block.text);
  if(owner!==reportPreviewBody || sequence!==reportPreviewSequence || !canTargetVersion(model.version_id) || !$('report-preview').open)return;
  setReport(true,model.version_id);
  reportTarget={schema_version:'pocketchat-report-target.v1',version_id:model.version_id,block_id:block.id,content_sha256:model.content_sha256,block_sha256:digest};
  reportTargetText=block.text;reportTargetSequence++;renderReportTarget();changedDraft();closeReportPreview();closeMaterials();
  notice('Block selected. Describe the replacement, preview the exact request, then confirm sending.');$('prompt').focus();
}
async function validateSelectedTarget() {
  const target=reportTarget,cid=current?.id,sequence=reportTargetSequence;
  const keys=['block_id','block_sha256','content_sha256','schema_version','version_id'];
  if(!target || typeof target!=='object' || JSON.stringify(Object.keys(target).sort())!==JSON.stringify(keys) ||
    target.schema_version!=='pocketchat-report-target.v1' || typeof target.block_id!=='string' || !target.block_id ||
    !/^[a-f0-9]{64}$/.test(target.content_sha256) || !/^[a-f0-9]{64}$/.test(target.block_sha256) ||
    !current || current.archived || current.artifacts[0]?.id!==target.version_id || report!==true || revision!==target.version_id || branchFrom ||
    current.runs.some(r=>['running','stopping'].includes(r.status)))throw new Error('The selected report target is stale or invalid. Choose the latest active version or leave this target.');
  if(!(databaseVersion>=6))throw new Error('Back up and enable block revisions before sending this target.');
  const artifact=await api('/api/conversations/'+cid+'/artifacts/'+target.version_id+'/view');
  const model=await api('/api/conversations/'+cid+'/artifacts/'+target.version_id+'/document');
  await validateAnalysisManifests(artifact.analysis_refs || [],cid);
  await validateReportDocument(model,{cid,aid:target.version_id,content:artifact.content,sources:artifact.sources,predecessor:artifact.predecessor,analysis_refs:artifact.analysis_refs || []});
  const blocks=model.blocks.filter(b=>b.id===target.block_id);
  const blockDigest=blocks.length===1 ? await sha256Text(blocks[0].text) : null;
  if(reportTarget!==target || sequence!==reportTargetSequence || current?.id!==cid || current.artifacts[0]?.id!==target.version_id || current.archived || !(databaseVersion>=6) || artifact.cid!==cid || artifact.id!==target.version_id ||
    model.content_sha256!==target.content_sha256 || blocks.length!==1 || blocks[0].kind==='separator' || blockDigest!==target.block_sha256)
    throw new Error('The selected report target changed or is unavailable. Choose it again before previewing.');
  reportTargetText=blocks[0].text;renderReportTarget();saveDraft();
}
$('leave-report-target').onclick=()=>{
  if(editingBlocked())return;
  const old=revision;setReport(true,old);changedDraft();notice('Block target cleared. Draft text and selected material retained.');$('prompt').focus();
};
$('report-upgrade').onclick=async()=>{
  if(editingBlocked() || current?.archived || databaseVersion!==5)return;
  mutation=true;busy(true);changedDraft();
  try{
    const result=await api('/api/report-upgrade',{});
    if(result.database_version!==6)throw new Error('Block revision upgrade was not confirmed. Draft retained.');
    databaseVersion=6;renderReportTarget();notice('Block revisions enabled. A verified pre-upgrade backup was saved. Preview again before sending.');
  }catch(e){notice(e.message);}finally{mutation=false;renderReportTarget();busy(false);}
};
function labelReportResponse(c,section,message,artifact) {
  const label=node('p','Raw model response · the full saved report is available separately.','report-response-label');
  const button=node('button','View full saved report','report-response-action');button.type='button';
  button.setAttribute('aria-label','View full saved report '+artifact.id);button.onclick=()=>viewReport(c.id,artifact.id);
  section.append(label,button);
  if(!reportReceiptLabels.has(message.run_id))reportReceiptLabels.set(message.run_id,api('/api/runs/'+message.run_id).catch(()=>null));
  reportReceiptLabels.get(message.run_id).then(run=>{
    if(run?.conversation_id===c.id && run.request?.report_target)label.textContent='Replacement text · one selected block. The full assembled report is saved separately.';
  });
}
function reportDocumentFailure(identity=false) {
  const error=new Error(identity ? 'Report document identity mismatch.' : 'Invalid report document.');
  error.documentIdentity=identity;error.documentInvalid=!identity;return error;
}
function validateReportBlocks(blocks) {
  if(!Array.isArray(blocks) || blocks.length>2048)throw reportDocumentFailure();
  let cursor=0;
  for(const block of blocks){
    if(!block || typeof block.id!=='string' || !block.id ||
      !['heading','paragraph','list','table','code','separator'].includes(block.kind) ||
      typeof block.text!=='string' || !Number.isSafeInteger(block.start) || !Number.isSafeInteger(block.end) ||
      block.start!==cursor || block.end!==cursor+[...block.text].length)throw reportDocumentFailure();
    cursor=block.end;
  }
  return blocks.map(block=>block.text).join('');
}
async function validateReportDocument(model, owner) {
  if(!model || model.schema_version!=='pocketchat-report-document.v1' || model.conversation_id!==owner.cid ||
    model.version_id!==owner.aid || model.predecessor!==owner.predecessor ||
    (owner.predecessor===null ? model.comparison!==null : !model.comparison || model.comparison.base_version_id!==owner.predecessor))throw reportDocumentFailure(true);
  if(validateReportBlocks(model.blocks)!==owner.content || !Array.isArray(model.sources) ||
    JSON.stringify(model.sources)!==JSON.stringify(owner.sources))throw reportDocumentFailure();
  if(canonicalJson(model.analysis_refs || [])!==canonicalJson(owner.analysis_refs || []))throw reportDocumentFailure();
  await validateAnalysisManifests(model.analysis_refs || [],owner.cid);
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(owner.content));
  const sha=[...new Uint8Array(digest)].map(byte=>byte.toString(16).padStart(2,'0')).join('');
  if(model.content_sha256!==sha)throw reportDocumentFailure();
  if(model.comparison){
    const changes=model.comparison.changes;
    if(!Array.isArray(changes) || changes.length>4096)throw reportDocumentFailure();
    const before=[],after=[];
    for(const change of changes){
      if(!change || !['equal','insert','delete','replace'].includes(change.kind) ||
        !Array.isArray(change.before) || !Array.isArray(change.after) ||
        (change.kind==='insert' && change.before.length) || (change.kind==='delete' && change.after.length))throw reportDocumentFailure();
      if(change.kind==='equal' && JSON.stringify(change.before.map(b=>[b?.kind,b?.text]))!==JSON.stringify(change.after.map(b=>[b?.kind,b?.text])))throw reportDocumentFailure();
      before.push(...change.before);after.push(...change.after);
    }
    validateReportBlocks(before);
    if(validateReportBlocks(after)!==owner.content || JSON.stringify(after)!==JSON.stringify(model.blocks))throw reportDocumentFailure();
  }
}
function appendReportBlocks(parent, blocks, targetModel=null) {
  for(const block of blocks){
    const item=node('div',undefined,'report-block');
    item.append(node('p','Block '+block.id+' · '+block.kind+' · code points '+block.start+'–'+block.end,'report-block-meta'),
      node('pre',block.text,'report-block-text'));
    if(targetModel && block.kind!=='separator'){
      const button=node('button','Revise this block','report-target-action');button.type='button';button.dataset.versionId=targetModel.version_id;
      button.setAttribute('aria-label','Revise this block '+block.id+' in report version '+targetModel.version_id);
      button.disabled=!canTargetVersion(targetModel.version_id);button.onclick=()=>selectReportTarget(targetModel,block);item.append(button);
    }
    parent.append(item);
  }
}
function renderReportDocument(model) {
  const region=$('report-document'),heading=node('h3','Structure & changes');heading.id='report-document-heading';
  region.replaceChildren(heading,node('p','Conversation: '+model.conversation_id),node('p','After · report version: '+model.version_id),
    node('p','SHA-256: '+model.content_sha256),node('p','Limited Markdown structure. Offsets count Unicode code points; saved text remains authoritative.'));
  const sources=node('details'),manifest=node('pre',JSON.stringify(model.sources,null,2),'report-source-manifest');
  sources.append(node('summary','Report source manifest'),node('p','Report-level provenance does not verify individual blocks or facts.'),manifest);region.append(sources);
  appendReportAnalyses(region,model.analysis_refs || []);
  const currentBlocks=node('section',undefined,'report-current');currentBlocks.append(node('h4','Current blocks'));appendReportBlocks(currentBlocks,model.blocks,model);region.append(currentBlocks);
  if(model.comparison===null){region.append(node('p','First version: no predecessor is saved, so there is no earlier version to compare.'));return;}
  const comparison=node('section',undefined,'report-comparison');
  comparison.append(node('h4','Text changes'),node('p','Before · report version: '+model.comparison.base_version_id),node('p','After · report version: '+model.version_id),
    node('p','Exact text comparison. Moved text appears as removal and addition. Block IDs are conservative; matching text can have different IDs.'));
  if(model.comparison.changes.every(change=>change.kind==='equal'))comparison.append(node('p','No text changes from the saved predecessor.'));
  const labels={equal:'Unchanged',insert:'Added',delete:'Removed',replace:'Replaced'};
  for(const change of model.comparison.changes){
    const item=node('section',undefined,'report-change report-change-'+change.kind);item.append(node('h5',labels[change.kind]));
    if(change.before.length){item.append(node('p','Before · report version: '+model.comparison.base_version_id));appendReportBlocks(item,change.before);}
    if(change.after.length){item.append(node('p','After · report version: '+model.version_id));appendReportBlocks(item,change.after);}
    comparison.append(item);
  }
  region.append(comparison);
}
async function openReportDocument() {
  const owner=reportPreviewBody,dialog=$('report-preview'),previewSequence=reportPreviewSequence;
  if(!owner || opening || current?.id!==owner.cid || !dialog.open)return;
  const sequence=++reportDocumentSequence;
  const ownsView=()=>reportPreviewBody===owner && sequence===reportDocumentSequence && previewSequence===reportPreviewSequence &&
    !opening && current?.id===owner.cid && dialog.open;
  $('report-document').replaceChildren();$('report-document').hidden=true;
  $('report-document-open').setAttribute('aria-expanded','false');$('report-document-open').setAttribute('aria-busy','true');
  $('report-document-status').textContent='Loading structure & changes…';
  try {
    const model=await api('/api/conversations/'+owner.cid+'/artifacts/'+owner.aid+'/document');
    if(!ownsView())return;
    await validateReportDocument(model,owner);
    if(!ownsView())return;
    renderReportDocument(model);$('report-document').hidden=false;
    $('report-document-open').setAttribute('aria-expanded','true');
    $('report-document-status').textContent='Structure & changes loaded. Reading stays local; nothing was sent.';
  } catch(error) {
    if(!ownsView())return;
    // Never echo response content or a remote error into this local status.
    $('report-document-status').textContent=(error.status===413 ? 'Report structure budget exceeded. ' : error.documentIdentity ? 'Report document identity mismatch. ' : error.documentInvalid ? 'Invalid report document. ' : '')+
      'Structure & changes unavailable. Saved preview and exports remain available. Try Structure & changes again.';
  } finally {
    if(ownsView())$('report-document-open').setAttribute('aria-busy','false');
  }
}
function closeCsv() {
  csvSequence++;csvOwner=null;csvWorkbench=null;
  if($('csv-dialog').open)$('csv-dialog').close();
  $('csv-table').replaceChildren();$('csv-meta').textContent='';$('csv-status').textContent='';
  $('csv-workbench').hidden=true;$('csv-types').replaceChildren();$('csv-steps').replaceChildren();
  $('csv-review').textContent='';$('csv-review').hidden=true;$('csv-run').disabled=true;
}
function csvBusy(value) {
  for(const id of ['csv-columns','csv-start','csv-end','csv-apply','csv-reload'])$(id).disabled=value;
}
function validateCsv(model,owner,selection=null) {
  if(model?.schema_version!=='pocketchat-csv-preview.v1' || model.source?.conversation_id!==owner.cid ||
    model.source?.id!==owner.sid || model.source?.sha256!==owner.sha256 || model.source?.name!==owner.name)throw new Error('CSV source identity mismatch.');
  if(!Number.isInteger(model.total_rows) || model.total_rows<0 || model.total_rows>2000 ||
    !Number.isInteger(model.total_columns) || model.total_columns<1 || model.total_columns>32 || typeof model.bom!=='boolean')throw new Error('Invalid CSV table.');
  const chosen=selection || {columns:Array.from({length:model.total_columns},(_,i)=>i),row_start:1,row_end:model.total_rows};
  if(JSON.stringify(model.selection)!==JSON.stringify(chosen)){
    // Object field ordering is not part of the API contract.
    if(JSON.stringify(model.selection?.columns)!==JSON.stringify(chosen.columns) ||
      model.selection?.row_start!==chosen.row_start || model.selection?.row_end!==chosen.row_end)throw new Error('CSV selection identity mismatch.');
  }
  // Header whitespace admission belongs to the shared parser; JS trim removes U+FEFF.
  if(!Array.isArray(model.headers) || model.headers.length!==chosen.columns.length ||
    !model.headers.every(h=>typeof h==='string' && h.length>0 && [...h].length<=2048) ||
    !Array.isArray(model.types) || model.types.length!==chosen.columns.length || !model.types.every(t=>t==='text') ||
    !Array.isArray(model.rows) || model.rows.length!==Math.max(0,chosen.row_end-chosen.row_start+1))throw new Error('Invalid CSV table.');
  if(owner.headers && (model.total_rows!==owner.totalRows || model.total_columns!==owner.headers.length ||
    !model.headers.every((h,i)=>h===owner.headers[chosen.columns[i]])))throw new Error('CSV selection identity mismatch.');
  for(const [index,row] of model.rows.entries())if(row.row_number!==chosen.row_start+index+1 ||
    !Array.isArray(row.values) || row.values.length!==model.headers.length ||
    !row.values.every(v=>typeof v==='string' && [...v].length<=2048))throw new Error('Invalid CSV row.');
}
function renderCsv(model) {
  const table=node('table'),caption=node('caption','Selected local CSV · all values are text');table.append(caption);
  const head=node('thead'),titles=node('tr');
  const corner=node('th','Original row');corner.setAttribute('scope','col');titles.append(corner);
  for(const header of model.headers){const th=node('th',header);th.setAttribute('scope','col');titles.append(th);}
  head.append(titles);table.append(head);const body=node('tbody');
  for(const row of model.rows){const tr=node('tr'),number=node('th',String(row.row_number));number.setAttribute('scope','row');tr.append(number);
    for(const value of row.values)tr.append(node('td',value));body.append(tr);}
  table.append(body);$('csv-table').replaceChildren(table);
  const s=model.selection;
  $('csv-meta').textContent=model.source.name+' · '+model.source.citation+' · SHA-256 '+model.source.sha256+
    ' · '+(model.bom?'UTF-8 BOM present':'UTF-8 without BOM')+' · '+model.total_rows+' data rows · '+model.total_columns+
    ' columns. Showing data rows '+s.row_start+'–'+s.row_end+'; column indexes '+s.columns.join(', ')+'.';
  $('csv-status').textContent='Local preview. Nothing sent or saved as a result. Original row numbers include the header. '+
    (model.rows.length ? '' : 'The table has no data rows.');
}
async function viewCsv(cid,sid) {
  if(opening || current?.id!==cid)return;
  const source=current.sources.find(s=>s.id===sid);if(!source)return;
  closeAnalysis();closeCsv();const owner={cid,sid,name:source.name,sha256:source.sha256};csvOwner=owner;
  $('csv-dialog').showModal();await loadCsv(owner);
}
async function loadCsv(owner=csvOwner,selection=null) {
  if(!owner || opening || current?.id!==owner.cid || !$('csv-dialog').open)return;
  const sequence=++csvSequence,owns=()=>csvOwner===owner && sequence===csvSequence && current?.id===owner.cid && !opening && $('csv-dialog').open;
  csvWorkbench=null;$('csv-workbench').hidden=true;csvBusy(true);$('csv-table').replaceChildren();$('csv-meta').textContent='';$('csv-status').textContent='Reading saved CSV…';
  try{
    const model=await api('/api/conversations/'+owner.cid+'/sources/'+owner.sid+'/csv',selection ? {source_sha256:owner.sha256,...selection}:undefined);
    if(!owns())return;validateCsv(model,owner,selection);
    if(!selection){owner.headers=model.headers;owner.totalRows=model.total_rows;
      $('csv-columns').value=model.selection.columns.join(',');$('csv-start').value='1';$('csv-end').value=String(model.total_rows);}
    renderCsv(model);csvWorkbench={owner,model,types:model.headers.map(()=>'text'),steps:[],sortKeys:[],review:null,working:false};
    $('csv-op').value='filter';$('csv-op-comparison').value='eq';$('csv-op-value').value='';$('csv-op-columns').value='';
    $('csv-sort-descending').checked=false;$('csv-chart-kind').value='none';$('csv-chart-unit').value='';
    renderCsvWorkbench();
  }catch(error){if(owns())$('csv-status').textContent='CSV preview unavailable: '+error.message+' Reopen all rows to retry.';}
  finally{if(owns())csvBusy(false);}
}
async function applyCsvSelection() {
  if(!csvOwner || !csvOwner.headers)return;
  const parts=$('csv-columns').value.split(',').map(v=>v.trim());
  const integer=value=>/^(0|[1-9][0-9]*)$/.test(value);
  if(!parts.length || !parts.every(integer) || !integer($('csv-start').value) || !integer($('csv-end').value)){
    $('csv-status').textContent='Use comma-separated column indexes and whole data-row numbers.';return;
  }
  await loadCsv(csvOwner,{columns:parts.map(Number),row_start:Number($('csv-start').value),row_end:Number($('csv-end').value)});
}
function canonicalJson(value) {
  return JSON.stringify(value,(_,item)=>item && typeof item==='object' && !Array.isArray(item) ?
    Object.fromEntries(Object.keys(item).sort().map(key=>[key,item[key]])) : item);
}
function analysisStorageKey() { return receiptKey ? receiptKey.replace('pocketchat.pending-request.v2:','pocketchat.pending-analysis.v1:') : ''; }
function readAnalysisReceipt() {
  analysisPending=null;analysisReceiptError='';
  const key=analysisStorageKey();if(!key)return;
  try {
    const raw=sessionStorage.getItem(key);if(!raw)return;
    const saved=JSON.parse(raw);
    if(!saved || !/^[a-zA-Z0-9_-]{3,80}$/.test(saved.cid) ||
      !/^[a-zA-Z0-9_-]{3,80}$/.test(saved.request_id) || saved.body?.request_id!==saved.request_id ||
      typeof saved.body.source_id!=='string' || !saved.body.selection || !Array.isArray(saved.body.types) || !Array.isArray(saved.body.steps))
      throw new Error('Invalid receipt.');
    analysisPending=saved;
  } catch { analysisReceiptError='The saved CSV request receipt cannot be read. No calculation will be submitted or replayed.'; }
}
function analysisReceiptToken(saved=analysisPending) { return saved ? canonicalJson(saved) : ''; }
function renderAnalysisPending(message='') {
  readAnalysisReceipt();
  const present=Boolean(analysisPending || analysisReceiptError),checked=Boolean(analysisPending && analysisReceiptChecked===analysisReceiptToken());
  for(const prefix of ['analysis','csv']) {
    $(prefix+'-pending').hidden=!present;
    $(prefix+'-pending-status').textContent=analysisReceiptError || message || (checked ?
      'No result was saved for this request ID. The receipt is retained. Recalculation requires its separate button.' : analysisPending ?
      'Unresolved CSV request '+analysisPending.request_id+' · conversation '+analysisPending.cid+'. Recover its saved result before starting another calculation. Nothing is replayed automatically.' : '');
    $(prefix+'-recover').disabled=analysisBusy || !analysisPending;
    $(prefix+'-recalculate').hidden=!checked;
    $(prefix+'-recalculate').disabled=!checked || analysisBusy || current?.id!==analysisPending?.cid || Boolean(current?.archived) || editingBlocked() || ![7,8].includes(databaseVersion);
    $(prefix+'-pending-input').textContent=analysisPending ? JSON.stringify(analysisPending.body,null,2) : '';
  }
}
function renderAnalyses() {
  $('analyses').replaceChildren();
  if(!current?.analyses?.length)$('analyses').append(node('p','Run a reviewed CSV recipe to save an exact local result.','empty-note'));
  for(const item of current?.analyses || []) {
    const cid=current.id;
    const card=node('div',undefined,'artifact');card.append(node('strong','CSV result · '+item.id.slice(0,8)),node('small',new Date(item.created*1000).toLocaleString()));
    const button=node('button','Open exact result');button.type='button';button.setAttribute('aria-label','Open CSV result '+item.id);
    button.onclick=()=>viewAnalysis(cid,item.id);
    const use=node('button','Use result in report','analysis-report-select');use.type='button';use.setAttribute('aria-label','Use CSV result '+item.id+' in report');use.disabled=editingBlocked() || Boolean(current.archived);use.onclick=()=>selectAnalysisForReport(cid,item.id);
    card.append(button,use);$('analyses').append(card);
  }
  renderAnalysisPending();
}
function invalidateCsvReview() {
  if(csvWorkbench)csvWorkbench.review=null;
  $('csv-review').textContent='';$('csv-review').hidden=true;$('csv-run').disabled=true;
}
function csvIndex(value,width) {
  if(!/^(0|[1-9][0-9]*)$/.test(String(value)) || Number(value)>=width)throw new Error('Choose an existing current column index.');
  return Number(value);
}
function csvIndexes(value,width,empty=false) {
  if(value==='' && empty)return [];
  const columns=value.split(',').map(item=>csvIndex(item.trim(),width));
  if(!columns.length || new Set(columns).size!==columns.length)throw new Error('Choose distinct current column indexes.');
  return columns;
}
function csvSchema(work=csvWorkbench) {
  if(!work)throw new Error('Preview a CSV selection first.');
  let headers=[...work.model.headers],types=[...work.types];
  for(const step of work.steps) {
    const width=headers.length;
    if(step.op==='filter') {
      const column=csvIndex(step.column,width);
      if(step.comparison==='contains' && types[column]!=='text')throw new Error('Contains requires a text column.');
    } else if(step.op==='sort') {
      if(!step.columns.length)throw new Error('Add at least one sort key.');
      for(const key of step.columns)csvIndex(key.column,width);
    } else if(step.op==='deduplicate' || step.op==='group') {
      for(const column of step.columns)csvIndex(column,width);
      if(step.op==='group') {
        if(step.value_column!==null && types[csvIndex(step.value_column,width)]!=='decimal')throw new Error('Grouped sums and means require a declared decimal column.');
        const numeric=step.value_column!==null;
        headers=step.columns.map(c=>'Group: '+headers[c]).concat(numeric ? ['Rows','Valid numbers','Sum','Mean'] : ['Rows']);
        types=step.columns.map(c=>types[c]).concat(numeric ? ['decimal','decimal','decimal','decimal'] : ['decimal']);
      }
    } else throw new Error('Choose a supported fixed operation.');
    if(headers.length>maxCsvResultColumns)throw new Error('The current result exceeds '+maxCsvResultColumns+' columns.');
  }
  return {headers,types};
}
function csvFillColumns(id,schema,decimal=false,optional=false) {
  const select=$(id),previous=select.value;select.replaceChildren();
  if(optional){const option=node('option','Count rows only');option.value='';select.append(option);}
  const values=optional ? [''] : [];
  schema.headers.forEach((header,index)=>{
    if(decimal && schema.types[index]!=='decimal')return;
    const option=node('option',index+' · '+header+' · '+schema.types[index]);option.value=String(index);select.append(option);values.push(String(index));
  });
  select.value=values.includes(previous) ? previous : values[0] ?? '';
}
function renderCsvOperation() {
  const work=csvWorkbench;if(!work)return;
  const op=$('csv-op').value;
  $('csv-single-column').hidden=!['filter','sort'].includes(op);
  $('csv-filter-fields').hidden=op!=='filter';$('csv-sort-fields').hidden=op!=='sort';
  $('csv-multiple-columns').hidden=!['deduplicate','group'].includes(op);$('csv-group-fields').hidden=op!=='group';
  const empty=['is_empty','not_empty'].includes($('csv-op-comparison').value);$('csv-op-value').disabled=empty || work.working;
  $('csv-sort-keys').replaceChildren();
  for(const [index,key] of work.sortKeys.entries()) {
    const item=node('li','Column '+key.column+' · '+(key.descending?'descending':'ascending')+' '),remove=node('button','Remove key');remove.type='button';
    remove.onclick=()=>{if(work!==csvWorkbench || work.working)return;work.sortKeys.splice(index,1);invalidateCsvReview();renderCsvOperation();};item.append(remove);$('csv-sort-keys').append(item);
  }
}
function renderCsvWorkbench() {
  const work=csvWorkbench;$('csv-workbench').hidden=!work;if(!work)return;
  $('csv-types').replaceChildren();
  work.model.headers.forEach((header,index)=>{
    const label=node('label','Column '+work.model.selection.columns[index]+' · '+header+' '),select=node('select');
    select.setAttribute('aria-label','Type for column '+work.model.selection.columns[index]+' '+header);
    for(const kind of ['text','decimal','date']){const option=node('option',kind==='date'?'date · YYYY-MM-DD':kind);option.value=kind;select.append(option);}
    select.value=work.types[index];select.disabled=work.working;
    select.onchange=()=>{if(work!==csvWorkbench || work.working)return;work.types[index]=select.value;invalidateCsvReview();renderCsvWorkbench();};
    label.append(select);$('csv-types').append(label);
  });
  $('csv-steps').replaceChildren();
  for(const [index,step] of work.steps.entries()) {
    const item=node('li',canonicalJson(step)+' '),remove=node('button','Remove step '+(index+1));remove.type='button';remove.disabled=work.working;
    remove.onclick=()=>{if(work!==csvWorkbench || work.working)return;work.steps.splice(index,1);work.sortKeys=[];invalidateCsvReview();renderCsvWorkbench();};item.append(remove);$('csv-steps').append(item);
  }
  let schema;
  try{schema=csvSchema(work);$('csv-output-schema').textContent='Current output columns: '+schema.headers.map((name,i)=>i+' · '+name+' ('+schema.types[i]+')').join('; ');}
  catch(error){schema={headers:[],types:[]};$('csv-output-schema').textContent='Review the remaining steps: '+error.message;}
  csvFillColumns('csv-op-column',schema);csvFillColumns('csv-group-value',schema,true,true);
  csvFillColumns('csv-chart-x',schema);csvFillColumns('csv-chart-y',schema,true);
  $('csv-chart-fields').hidden=$('csv-chart-kind').value==='none';
  $('analysis-upgrade').hidden=[7,8].includes(databaseVersion);
  $('analysis-upgrade').disabled=work.working || editingBlocked() || Boolean(current?.archived) || ![5,6].includes(databaseVersion);
  $('csv-upgrade-status').textContent=[7,8].includes(databaseVersion) ? (current?.archived ? 'Archived conversation: preview and saved exports are available; new calculations are disabled.' : '') :
    'Saving calculations requires an explicit upgrade with a verified backup. '+([5,6].includes(databaseVersion)?'Use Back up & enable CSV calculations.':'First upgrade this legacy workspace.');
  for(const id of ['csv-op','csv-op-column','csv-op-comparison','csv-op-columns','csv-group-value','csv-op-value','csv-sort-descending','csv-sort-add','csv-add-step','csv-chart-kind','csv-chart-x','csv-chart-y','csv-chart-unit','csv-review-open'])$(id).disabled=work.working;
  renderCsvOperation();renderAnalysisPending();
  $('csv-run').disabled=work.working || analysisBusy || !work.review || Boolean(current?.archived) || editingBlocked() || ![7,8].includes(databaseVersion) || Boolean(analysisPending || analysisReceiptError);
}
function addCsvStep() {
  const work=csvWorkbench;if(!work || work.working)return;
  invalidateCsvReview();
  try {
    if(work.steps.length>=8)throw new Error('A recipe allows at most eight steps. Remove a step before adding another.');
    const schema=csvSchema(work),width=schema.headers.length,op=$('csv-op').value;let step;
    if(op==='filter') {
      const column=csvIndex($('csv-op-column').value,width),comparison=$('csv-op-comparison').value;
      if(!['eq','ne','lt','le','gt','ge','contains','is_empty','not_empty'].includes(comparison))throw new Error('Choose a fixed comparison.');
      if(comparison==='contains' && schema.types[column]!=='text')throw new Error('Contains requires a text column.');
      step={op,column,comparison,...(['is_empty','not_empty'].includes(comparison)?{}:{value:$('csv-op-value').value})};
    } else if(op==='sort') {
      if(!work.sortKeys.length)throw new Error('Add at least one sort key, in priority order.');
      step={op,columns:work.sortKeys.map(key=>({...key}))};
    } else if(op==='deduplicate' || op==='group') {
      const columns=csvIndexes($('csv-op-columns').value,width,op==='group');step={op,columns};
      if(op==='group') {
        step.value_column=$('csv-group-value').value==='' ? null : csvIndex($('csv-group-value').value,width);
        if(step.value_column!==null && schema.types[step.value_column]!=='decimal')throw new Error('Choose a declared decimal column for sum and mean.');
      }
    } else throw new Error('Choose a supported fixed operation.');
    csvSchema({...work,steps:[...work.steps,step]});work.steps.push(step);work.sortKeys=[];
    $('csv-status').textContent='Step added. Review the exact range and ordered recipe before running.';renderCsvWorkbench();
  } catch(error){$('csv-status').textContent=error.message;}
}
function csvOptions() {
  const work=csvWorkbench;if(!work || csvOwner!==work.owner || current?.id!==work.owner.cid || !$('csv-dialog').open)throw new Error('Preview a CSV selection first.');
  const schema=csvSchema(work),model=work.model,selection={columns:csvIndexes($('csv-columns').value,model.total_columns),row_start:Number($('csv-start').value),row_end:Number($('csv-end').value)};
  if(canonicalJson(selection)!==canonicalJson(model.selection))throw new Error('Preview this selection before reviewing or running it.');
  if(!work.types.every(type=>['text','decimal','date'].includes(type)))throw new Error('Declare text, decimal or date for every input column.');
  let chart=null;
  if($('csv-chart-kind').value!=='none') {
    const kind=$('csv-chart-kind').value;if(!['bar','line'].includes(kind))throw new Error('Choose a fixed bar or line chart.');
    const x=csvIndex($('csv-chart-x').value,schema.headers.length),y=csvIndex($('csv-chart-y').value,schema.headers.length),unit=$('csv-chart-unit').value;
    if(schema.types[y]!=='decimal')throw new Error('A chart requires a decimal value column.');
    if(new TextEncoder().encode(unit).length>80)throw new Error('Chart unit exceeds 80 UTF-8 bytes.');
    chart={kind,x,y,unit};
  }
  return {source_id:work.owner.sid,selection:{source_sha256:work.owner.sha256,...selection},types:[...work.types],steps:JSON.parse(JSON.stringify(work.steps)),chart};
}
function describeAnalysisInput(input) {
  const source=input.source,s=input.selection;
  return 'Source: '+source.name+' · '+source.citation+'\nSource ID: '+source.id+'\nSource SHA-256: '+source.sha256+
    '\nInclusive data rows: '+s.row_start+'–'+s.row_end+' (original logical rows '+(s.row_start+1)+'–'+(s.row_end+1)+')'+
    '\nSelected source columns in order: '+s.columns.join(', ')+'\nDeclared types in that order: '+input.types.join(', ')+
    '\nOrdered fixed steps: '+(input.steps.length ? input.steps.map((step,i)=>'\n'+(i+1)+'. '+canonicalJson(step)).join('') : 'none')+
    '\nSaved chart: '+(input.chart ? canonicalJson(input.chart) : 'none')+
    '\nText is case-sensitive and whitespace-sensitive. Empty cells are null. Comparisons exclude null; sort is stable and null-last. Deduplication keeps the first current row. Numeric aggregation uses decimal arithmetic, at most 28 significant digits, and half-even means at six places.';
}
function reviewCsv() {
  const work=csvWorkbench;if(!work || work.working)return;
  invalidateCsvReview();
  try {
    const options=csvOptions();work.review=canonicalJson(options);
    $('csv-review').textContent=describeAnalysisInput({...options,source:work.model.source,selection:work.model.selection})+
      '\nRun and save creates one immutable local result. Close before Run saves nothing.';
    $('csv-review').hidden=false;$('csv-status').textContent='Review the range, declared types, ordered steps and chart above. Run and save is a separate action.';
    renderCsvWorkbench();
  }catch(error){$('csv-status').textContent=error.message;}
}
async function runCsv() {
  const work=csvWorkbench;if(!work || work.working || analysisBusy || !work.review || ![7,8].includes(databaseVersion) || editingBlocked() || current?.archived)return;
  let options;
  try {
    options=csvOptions();if(canonicalJson(options)!==work.review){invalidateCsvReview();throw new Error('The range or recipe changed. Review again before running.');}
    readAnalysisReceipt();if(analysisPending || analysisReceiptError)throw new Error(analysisReceiptError || 'Recover the saved request receipt before starting another calculation.');
    const request_id=crypto.randomUUID().replaceAll('-',''),saved={cid:work.owner.cid,request_id,body:{request_id,...options}},key=analysisStorageKey();
    if(!key)throw new Error('This browser has no workspace receipt key.');
    try{sessionStorage.setItem(key,JSON.stringify(saved));if(sessionStorage.getItem(key)!==JSON.stringify(saved))throw new Error('Readback failed.');}
    catch{throw new Error('The request receipt could not be saved in browser storage. No calculation was submitted.');}
    analysisPending=saved;analysisReceiptChecked='';
    await submitAnalysis(saved,()=>csvWorkbench===work && csvOwner===work.owner && current?.id===saved.cid && !opening && $('csv-dialog').open,work);
  }catch(error){if(csvWorkbench===work)$('csv-status').textContent=error.message;}
}
async function submitAnalysis(saved,owns,work=null) {
  const token=analysisReceiptToken(saved);analysisBusy=true;if(work)work.working=true;
  renderAnalysisPending('Saving the bounded local calculation. Closing leaves its receipt available for recovery.');
  if(work){renderCsvWorkbench();csvBusy(true);$('csv-status').textContent='Running and saving exact local result…';}
  try {
    const record=await api('/api/conversations/'+saved.cid+'/analyses',saved.body);
    if(!owns())return;await validateAnalysis(record,{cid:saved.cid,body:saved.body});if(!owns())return;
    if(analysisReceiptToken()!==token)throw new Error('CSV request receipt identity changed.');
    sessionStorage.removeItem(analysisStorageKey());analysisPending=null;analysisReceiptChecked='';
    rememberAnalysis(record);showAnalysis(record);
  }catch(error) {
    if(!owns())return;
    if(error.status>=400 && error.status<500 && error.status!==408) {
      if(analysisReceiptToken()===token){sessionStorage.removeItem(analysisStorageKey());analysisPending=null;analysisReceiptChecked='';}
      const message='No result was saved: '+error.message;if(work)$('csv-status').textContent=message;else documentNotice(message);
    } else {
      const message='The save result is unknown. Recover saved result to check its receipt. No request will be replayed automatically.';
      if(work)$('csv-status').textContent=message;else documentNotice(message);
    }
  }finally {
    analysisBusy=false;if(work)work.working=false;renderAnalysisPending();
    if(work && csvWorkbench===work){csvBusy(false);renderCsvWorkbench();}
  }
}
async function recoverAnalysis(recalculate=false) {
  if(analysisBusy || opening)return;
  readAnalysisReceipt();const saved=analysisPending;if(!saved)return;
  const token=analysisReceiptToken(saved);
  try {
    if(current?.id!==saved.cid)await openConversation(saved.cid);
    const work=csvWorkbench,sequence=csvSequence,resultSequence=analysisSequence,panelSequence=materialsPanelSequence;
    const inCsv=$('csv-dialog').open,materialsOpen=$('materials-panel').open;
    const owns=()=>current?.id===saved.cid && !opening && analysisReceiptToken()===token &&
      csvSequence===sequence && analysisSequence===resultSequence && materialsPanelSequence===panelSequence &&
      (inCsv ? csvWorkbench===work && $('csv-dialog').open : Boolean($('materials-panel').open)===Boolean(materialsOpen));
    if(recalculate) {
      if(analysisReceiptChecked!==token || ![7,8].includes(databaseVersion) || editingBlocked() || current.archived)return;
      await submitAnalysis(saved,owns,work);return;
    }
    analysisBusy=true;renderAnalysisPending('Checking the saved request ID. Nothing is resubmitted.');
    try {
      const record=await api('/api/conversations/'+saved.cid+'/analysis-requests/'+saved.request_id);
      if(!owns())return;await validateAnalysis(record,{cid:saved.cid,body:saved.body});if(!owns())return;
      sessionStorage.removeItem(analysisStorageKey());analysisPending=null;analysisReceiptChecked='';rememberAnalysis(record);showAnalysis(record);
    }catch(error) {
      if(!owns())return;
      if(error.status===404){analysisReceiptChecked=token;renderAnalysisPending('No result was saved for this request ID. The receipt is retained. You may explicitly recalculate this exact request with the same ID.');}
      else renderAnalysisPending('Saved result recovery unavailable: '+error.message+' The receipt is retained; nothing was replayed.');
    }finally{analysisBusy=false;renderAnalysisPending(analysisReceiptChecked===token ? 'No result was saved for this request ID. The receipt is retained. Recalculation requires its separate button.' : '');if(csvWorkbench)renderCsvWorkbench();}
  }catch(error){documentNotice(error.message);}
}
async function validateAnalysis(record,owner) {
  const document=record?.document,input=document?.input,source=input?.source;
  const saved=current?.id===owner.cid && current.sources.find(item=>item.id===source?.id);
  if(!record || record.conversation_id!==owner.cid || typeof record.id!=='string' || !/^[a-zA-Z0-9_-]{3,80}$/.test(record.id) ||
    (owner.aid && record.id!==owner.aid) || typeof record.request_id!=='string' ||
    (owner.request_id && record.request_id!==owner.request_id) || document?.schema_version!=='pocketchat-csv-analysis.v1' ||
    source?.conversation_id!==owner.cid || !saved || source.sha256!==saved.sha256 || source.name!==saved.name || typeof source.citation!=='string')
    throw new Error('CSV result identity mismatch.');
  if(!input.selection || !Array.isArray(input.selection.columns) || !input.selection.columns.length || input.selection.columns.length>32 ||
    !input.selection.columns.every(column=>Number.isInteger(column) && column>=0 && column<32) ||
    new Set(input.selection.columns).size!==input.selection.columns.length || !Array.isArray(input.types) ||
    input.types.length!==input.selection.columns.length || !input.types.every(type=>['text','decimal','date'].includes(type)) ||
    !Array.isArray(input.steps) || input.steps.length>8 || !Object.hasOwn(input,'chart'))throw new Error('CSV result input identity mismatch.');
  if(owner.body) {
    const body=owner.body,selection={...body.selection};delete selection.source_sha256;
    if(record.request_id!==body.request_id || source.id!==body.source_id || source.sha256!==body.selection.source_sha256 ||
      canonicalJson({selection:input.selection,types:input.types,steps:input.steps,chart:input.chart})!==canonicalJson({selection,types:body.types,steps:body.steps,chart:body.chart}))
      throw new Error('CSV request and saved result identity mismatch.');
  }
  const table=document.table,summary=document.summary;
  if(!table || !Array.isArray(table.headers) || !table.headers.length || table.headers.length>maxCsvResultColumns ||
    !table.headers.every(header=>typeof header==='string') || !Array.isArray(table.types) || table.types.length!==table.headers.length ||
    !table.types.every(type=>['text','decimal','date'].includes(type)) || !Array.isArray(table.rows) || table.rows.length>2000 ||
    !summary || summary.output_rows!==table.rows.length || !Number.isInteger(summary.input_rows) ||
    summary.input_rows!==Math.max(0,input.selection.row_end-input.selection.row_start+1) || !Array.isArray(summary.steps) || !summary.rules)
    throw new Error('CSV result integrity mismatch.');
  for(const row of table.rows)if(!Array.isArray(row.values) || row.values.length!==table.headers.length ||
    !row.values.every(value=>typeof value==='string') || !Array.isArray(row.source_rows) || row.source_rows.length>2000 ||
    !row.source_rows.every(value=>Number.isInteger(value) && value>=input.selection.row_start+1 && value<=input.selection.row_end+1))
    throw new Error('CSV result row integrity mismatch.');
  if(document.input_sha256!==await sha256Text(canonicalJson(input)) ||
    document.output_sha256!==await sha256Text(canonicalJson({table,summary})))throw new Error('CSV result integrity digest mismatch.');
}
function closeAnalysis() {
  analysisSequence++;
  if(analysisOwner)for(const url of analysisOwner.urls)URL.revokeObjectURL(url);
  analysisOwner=null;
  if($('analysis-dialog').open)$('analysis-dialog').close();
  for(const id of ['analysis-status','analysis-meta','analysis-input','analysis-summary','analysis-rules','analysis-chart-meta','analysis-export-meta'])$(id).textContent='';
  $('analysis-table').replaceChildren();$('analysis-export-affected').replaceChildren();
  $('analysis-chart').hidden=true;$('analysis-chart').removeAttribute('src');$('analysis-chart-region').hidden=true;
  for(const id of ['analysis-chart-load','analysis-export-preview','analysis-export-download','analysis-use-report'])$(id).disabled=true;
}
function rememberAnalysis(record) {
  if(current?.id!==record.conversation_id)return;
  current.analyses=[{id:record.id,request_id:record.request_id,created:record.created},...(current.analyses || []).filter(item=>item.id!==record.id)];
  renderAnalyses();updateDocumentCount();
}
function renderAnalysis(record) {
  const document=record.document,table=document.table;
  $('analysis-title').textContent='Saved CSV result · '+record.id.slice(0,8);
  $('analysis-meta').textContent='Result ID: '+record.id+' · Request ID: '+record.request_id+'\nInput SHA-256: '+document.input_sha256+'\nOutput SHA-256: '+document.output_sha256;
  $('analysis-input').textContent=describeAnalysisInput(document.input);
  const rendered=node('table');rendered.append(node('caption','Exact immutable result · declared types · original logical source rows include the header'));
  const head=node('thead'),titles=node('tr'),corner=node('th','Original source rows');corner.setAttribute('scope','col');titles.append(corner);
  table.headers.forEach((header,index)=>{const title=node('th',header+' · '+table.types[index]);title.setAttribute('scope','col');titles.append(title);});
  head.append(titles);rendered.append(head);const body=node('tbody');
  for(const row of table.rows){const tr=node('tr'),lineage=node('th',row.source_rows.join(', '));lineage.setAttribute('scope','row');tr.append(lineage);for(const value of row.values)tr.append(node('td',value));body.append(tr);}
  rendered.append(body);$('analysis-table').replaceChildren(rendered);
  const summary=document.summary;
  $('analysis-summary').textContent='Input rows: '+summary.input_rows+'\nOutput rows: '+summary.output_rows+
    '\nRemoved by filters: '+summary.filtered_rows+'\nRemoved as duplicates: '+summary.deduplicated_rows+
    '\nOrdered step counts: '+(summary.steps.length ? summary.steps.map((step,index)=>'\n'+(index+1)+'. '+step.op+': '+step.before+' → '+step.after).join('') : 'no steps')+
    '\nDecimal means: '+summary.rules.mean_rounding+' rounding to '+summary.rules.mean_decimal_places+' decimal places. Empty numeric aggregates remain empty.';
  $('analysis-rules').textContent=Object.entries(summary.rules).map(([key,value])=>key.charAt(0).toUpperCase()+key.slice(1).replaceAll('_',' ')+': '+String(value)).join('\n');
  $('analysis-status').textContent='Saved local result. Input and output digests verified for this read. No model request was sent.'+(current?.archived?' Archived conversation: read and export are available.':'');
  const chart=document.input.chart;$('analysis-chart-region').hidden=!chart;$('analysis-chart-load').disabled=!chart;
  $('analysis-chart-meta').textContent=chart ? chart.kind+' chart · labels: '+table.headers[chart.x]+' · values: '+table.headers[chart.y]+
    ' · explicit unit: '+(chart.unit || '(none)')+'. The complete exact table above is the underlying data. Empty numeric values appear as gaps, never zero.' : '';
  $('analysis-export-preview').disabled=false;
  $('analysis-use-report').disabled=editingBlocked() || Boolean(current?.archived);
}
function showAnalysis(record) {
  closeCsv();closeAnalysis();analysisOwner={cid:record.conversation_id,aid:record.id,record,urls:new Set(),exportSequence:0,exportPreview:null,chartBusy:false,exportBusy:false};
  $('analysis-dialog').showModal();renderAnalysis(record);
}
async function viewAnalysis(cid,aid) {
  if(opening || current?.id!==cid)return;
  closeCsv();closeAnalysis();
  const saved=current.analyses?.find(item=>item.id===aid),owner={cid,aid,request_id:saved?.request_id,record:null,urls:new Set(),exportSequence:0,exportPreview:null,chartBusy:false,exportBusy:false};
  analysisOwner=owner;const sequence=analysisSequence;
  const owns=()=>analysisOwner===owner && sequence===analysisSequence && current?.id===cid && !opening && $('analysis-dialog').open;
  $('analysis-title').textContent='Saved CSV result';$('analysis-status').textContent='Reading saved CSV result…';$('analysis-dialog').showModal();
  try{const record=await api('/api/conversations/'+cid+'/analyses/'+aid);if(!owns())return;await validateAnalysis(record,owner);if(!owns())return;owner.record=record;renderAnalysis(record);}
  catch(error){if(owns())$('analysis-status').textContent='Saved CSV result unavailable: '+error.message;}
}
function ownsAnalysis(owner) { return analysisOwner===owner && Boolean(owner?.record) && current?.id===owner.cid && !opening && $('analysis-dialog').open; }
async function analysisBinary(path,options,type) {
  const response=await fetch(path,options);
  if(!response.ok)throw new Error((await response.json()).error || 'Saved result export unavailable.');
  if(response.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase()!==type)throw new Error('Saved result returned an invalid media type.');
  return response.blob();
}
async function loadAnalysisChart() {
  const owner=analysisOwner;if(!ownsAnalysis(owner) || !owner.record.document.input.chart || owner.chartBusy)return;
  owner.chartBusy=true;$('analysis-chart-load').disabled=true;
  try {
    const blob=await analysisBinary('/api/conversations/'+owner.cid+'/analyses/'+owner.aid+'/svg',undefined,'image/svg+xml');
    if(!ownsAnalysis(owner))return;
    if(blob.size>512*1024)throw new Error('Saved chart exceeds the display budget.');
    if(owner.chartURL){URL.revokeObjectURL(owner.chartURL);owner.urls.delete(owner.chartURL);}
    owner.chartURL=URL.createObjectURL(blob);owner.urls.add(owner.chartURL);$('analysis-chart').src=owner.chartURL;$('analysis-chart').hidden=false;
    $('analysis-status').textContent='Saved chart displayed with its exact underlying result table. Units and empty-value rules are shown beside it.';
  }catch(error){if(ownsAnalysis(owner))$('analysis-status').textContent='Saved chart unavailable: '+error.message;}
  finally{owner.chartBusy=false;if(ownsAnalysis(owner))$('analysis-chart-load').disabled=false;}
}
async function validateAnalysisExport(preview,owner) {
  const document=owner.record.document,table=document.table;
  if(preview?.result_id!==owner.aid || preview.output_sha256!==document.output_sha256 || preview.policy!=='office-safe-csv.v1' ||
    typeof preview.encoding!=='string' || typeof preview.rule!=='string' || !/^[a-f0-9]{64}$/.test(preview.csv_sha256) ||
    !/^[a-f0-9]{64}$/.test(preview.confirmation) || !Array.isArray(preview.affected) || preview.escaped_cells!==preview.affected.length)
    throw new Error('CSV export preview identity mismatch.');
  const seen=new Set();
  for(const cell of preview.affected) {
    const values=cell.row===1 ? table.headers : table.rows[cell.row-2]?.values,key=cell.row+':'+cell.column;
    if(!Number.isInteger(cell.row) || !Number.isInteger(cell.column) || cell.row<1 || cell.column<1 || cell.column>table.headers.length ||
      !values || values[cell.column-1]!==cell.original || cell.exported!=="'"+cell.original ||
      (cell.row>1 && table.types[cell.column-1]!=='text') || seen.has(key))throw new Error('CSV export changed-cell identity mismatch.');
    seen.add(key);
  }
  const value={...preview};delete value.confirmation;
  if(preview.confirmation!==await sha256Text(canonicalJson(value)))throw new Error('CSV export preview confirmation integrity mismatch.');
}
async function previewAnalysisExport() {
  const owner=analysisOwner;if(!ownsAnalysis(owner) || owner.exportBusy)return;
  const sequence=++owner.exportSequence;owner.exportPreview=null;
  $('analysis-export-download').disabled=true;$('analysis-export-affected').replaceChildren();$('analysis-export-meta').textContent='Reading the exact office-safe CSV copy policy…';
  try {
    const preview=await api('/api/conversations/'+owner.cid+'/analyses/'+owner.aid+'/export-preview');
    if(!ownsAnalysis(owner) || sequence!==owner.exportSequence)return;await validateAnalysisExport(preview,owner);
    if(!ownsAnalysis(owner) || sequence!==owner.exportSequence)return;
    owner.exportPreview=preview;
    $('analysis-export-meta').textContent=preview.encoding+' · '+preview.policy+' · '+preview.escaped_cells+' changed text cells. '+preview.rule+' Export SHA-256: '+preview.csv_sha256;
    if(!preview.affected.length)$('analysis-export-affected').append(node('p','No text cells change in this exported copy.'));
    for(const cell of preview.affected) {
      const item=node('div',undefined,'csv-export-cell');item.append(node('strong','Export row '+cell.row+', column '+cell.column+(cell.row===1?' (header)':'')),node('p','Original text:'),node('pre',cell.original),node('p','Exported text:'),node('pre',cell.exported));$('analysis-export-affected').append(item);
    }
    $('analysis-export-download').disabled=false;
  }catch(error){if(ownsAnalysis(owner) && sequence===owner.exportSequence)$('analysis-export-meta').textContent='CSV export preview unavailable: '+error.message;}
}
async function downloadAnalysisExport() {
  const owner=analysisOwner,preview=owner?.exportPreview;if(!ownsAnalysis(owner) || !preview || owner.exportBusy)return;
  owner.exportBusy=true;$('analysis-export-download').disabled=true;$('analysis-export-preview').disabled=true;
  try {
    const blob=await analysisBinary('/api/conversations/'+owner.cid+'/analyses/'+owner.aid+'/csv',
      {method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify({confirmation:preview.confirmation})},'text/csv');
    if(!ownsAnalysis(owner) || owner.exportPreview!==preview)return;
    const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await blob.arrayBuffer())),value=>value.toString(16).padStart(2,'0')).join('');
    if(!ownsAnalysis(owner) || owner.exportPreview!==preview)return;
    if(digest!==preview.csv_sha256)throw new Error('CSV export digest differs from the reviewed copy.');
    const url=URL.createObjectURL(blob),link=node('a');owner.urls.add(url);link.href=url;link.download='csv-result-'+owner.aid.slice(0,8)+'.csv';link.click();
    setTimeout(()=>{if(owner.urls.delete(url))URL.revokeObjectURL(url);},1000);
    $('analysis-export-meta').textContent='Reviewed CSV copy downloaded. SHA-256: '+digest+'. The immutable source and saved result are unchanged.';
  }catch(error){if(ownsAnalysis(owner))$('analysis-export-meta').textContent='CSV copy download unavailable: '+error.message;}
  finally{owner.exportBusy=false;if(ownsAnalysis(owner)){$('analysis-export-download').disabled=!owner.exportPreview;$('analysis-export-preview').disabled=false;}}
}
function closeMaterial() {
  materialSequence++;
  const dialog=$('material-preview');
  if(dialog?.open)dialog.close();
  if($('material-text'))$('material-text').textContent='';
  if($('material-meta'))$('material-meta').textContent='';
  if($('material-status'))$('material-status').textContent='';
}
async function viewMaterial(cid, sid) {
  if(opening || current?.id!==cid)return;
  closeMaterial();
  const sequence=materialSequence;
  const dialog=$('material-preview');
  $('material-title').textContent='Saved material';
  $('material-status').textContent='Loading local copy…';
  dialog.showModal();
  try {
    const source=await api(`/api/conversations/${cid}/sources/${sid}`);
    if(opening || sequence!==materialSequence || current?.id!==cid || !dialog.open)return;
    if(source.conversation_id!==cid || source.id!==sid)throw new Error('Material identity mismatch.');
    $('material-title').textContent=source.name;
    $('material-meta').textContent=`${source.citation} · ${source.bytes} bytes · SHA-256 ${source.sha256}`;
    $('material-text').textContent=source.text;
    $('material-status').textContent='Saved local copy. Viewing does not select it or send a request.';
  } catch(e) {
    if(opening || sequence!==materialSequence || current?.id!==cid || !dialog.open)return;
    $('material-status').textContent='Material could not be read: '+e.message;
  }
}
async function openConversation(cid) {
  closeAnalysis();
  closeCsv();
  closeMaterial();
  closeReportPreview();
  if(opening||mutation||legacyPending)throw new Error('Wait for the current action or resolve the saved receipt before switching.');
  if((activeRun||lastSubmission) && current?.id!==cid)throw new Error('Wait for this request to finish before switching conversations.');
  saveDraft(); opening=true; busy(true);
  try {
    const c=await api('/api/conversations/'+cid); notice(); current=c; restoreDraft(); renderConversation(c); closeNavigation();
    const running=c.runs.find(r=>['running','stopping'].includes(r.status));
    if(running)watch(running.id);
    else if(c.runs[0] && ['failed','cancelled','unknown'].includes(c.runs[0].status))showFailure(await api('/api/runs/'+c.runs[0].id));
  } finally { opening=false; busy(Boolean(activeRun||lastSubmission)); }
}
async function ensureConversation() {
  if(!current){
    const c=await api('/api/conversations',{title:'New conversation'});
    current=c; saveDraft(); sessionStorage.removeItem(draftPrefix+'new');
    sessionStorage.setItem(viewKey,c.id); await refreshList(); renderConversation(c);
  }
  return current.id;
}
function showFailure(r) {
  const cid=current?.id;
  notice(r.error || 'The request did not finish.');const retry=node('button','Review & retry');
  retry.onclick=async()=>{
    if(!cid || editingBlocked() || current?.id!==cid || current.archived)return;
    const request=r.request.wire || r.request,oldText=JSON.stringify(reportTarget)===JSON.stringify(request.report_target) ? reportTargetText : '';
    $('prompt').value=request.prompt;selected=new Set(request.source_ids);setReport(request.intent==='report',request.revision_id);setBranch(request.branch_from || null);
    reportAnalysisRefs=Array.isArray(request.analysis_refs) ? request.analysis_refs : [];
    reportTarget=request.report_target || null;reportTargetText=oldText;reportTargetSequence++;renderReportTarget();renderConversation(current);changedDraft();
    notice('Review the request, then send to retry.');$('prompt').focus();
    if(reportTarget && !reportTargetText){
      const target=reportTarget,cid=current?.id;
      try{await validateSelectedTarget();}catch{if(reportTarget===target && current?.id===cid)$('report-target-status').textContent='Original block is unavailable or stale. Sending refuses until this exact target is valid; leave it to choose another.';}
    }
  };$('notice').append(' ',retry);
}
function watch(rid) {
  const sequence=++watchSequence,cid=current?.id;
  const ownsView=()=>sequence===watchSequence && activeRun===rid && current?.id===cid;
  activeRun=rid;busy(true);if(polling)clearTimeout(polling);
  const poll=async()=>{try{
    const r=await api('/api/runs/'+rid);if(!ownsView())return;
    $('pending').hidden=false;$('pending').textContent=r.status==='stopping'?'Stopping… waiting for the running request to exit.':'Working on your request…';
    const follow=$('messages').scrollHeight-$('messages').scrollTop-$('messages').clientHeight<80;
    if(['running','stopping'].includes(r.status) && !$('pending-message') && !current?.messages.some(m=>m.run_id===rid)){
      $('messages').querySelector('.welcome')?.remove();
      const pending=node('section',undefined,'message user pending-turn');pending.id='pending-message';pending.dataset.pending='true';pending.setAttribute('aria-label','Your message, not yet saved');
      pending.append(node('p',r.request.prompt),node('small','Not saved until the request completes.','pending-label'));$('messages').append(pending);
    }
    let preview=$('stream-preview');if(!preview){preview=node('div',undefined,'message streaming');preview.id='stream-preview';$('messages').append(preview);}preview.textContent=r.preview || 'Thinking…';
    if(['running','stopping'].includes(r.status)){if(follow)$('messages').scrollTop=$('messages').scrollHeight;polling=setTimeout(poll,350);return;}
    const conversation=await api('/api/conversations/'+r.conversation_id);
    if(!ownsView())return;
    $('pending').hidden=true;preview.remove();renderConversation(conversation);activeRun=null;polling=null;
    if(r.status==='completed' && r.request.intent==='report') { const saved=current.artifacts.find(a=>a.run_id===r.id);if(saved){setReport(true,saved.id);saveDraft();openMaterials();} }
    lastSubmission=null;sessionStorage.removeItem(receiptKey);busy(false);focusComposer();
    if(r.status!=='completed')showFailure(r);else notice('');
    try{await refreshList();}catch(e){
      if(sequence===watchSequence && current?.id===cid)$('notice').append(node('p','Request finished, but conversation list refresh failed: '+e.message));
    }
    if(sequence===watchSequence && current?.id===cid && legacyPending)showLegacyReceipt();
  }catch(e){if(!ownsView())return;notice(e.message+' Status is unknown; reconnect before retrying.');polling=setTimeout(poll,2000);}};poll();
}
function uncertainSubmission(error) {
  busy(true);$('stop').hidden=true;notice(error.message + ' The outcome is unknown. Recover the same request before sending anything else.');
  const recover=node('button','Recover request');recover.onclick=()=>dispatchPending();$('notice').append(' ',recover);
}
async function dispatchPending() {
  if(!lastSubmission)return;
  try {
    const {cid,body}=lastSubmission;
    if((body.report_target || body.analysis_refs?.length) && !lastSubmission.confirmation){const e=new Error('Report recovery needs its original confirmed preview. Keep the draft and review again.');e.requestNotAccepted=true;throw e;}
    const r=lastSubmission.confirmation ? await api('/api/conversations/'+cid+'/confirmed',{message:body,confirmation:lastSubmission.confirmation}) : await api('/api/conversations/'+cid+'/runs',body);
    if(current?.id===cid && $('prompt').value===body.prompt){$('prompt').value='';setBranch(null);saveDraft();}
    $('consent').checked=false;notice();watch(r.id);
  }catch(e){
    if(e.requestNotAccepted || [400,403,404,413,415].includes(e.status)){lastSubmission=null;sessionStorage.removeItem(receiptKey);$('consent').checked=false;busy(false);notice(e.message);}
    else uncertainSubmission(e);
  }
}
function requestBody() {
  const body={prompt:$('prompt').value,intent:report?'report':'chat',source_ids:[...selected],revision_id:revision,request_id:crypto.randomUUID(),consent:true};
  if(branchFrom)body.branch_from=branchFrom;
  if(reportTarget)body.report_target={...reportTarget};
  if(report && !branchFrom && reportAnalysisRefs.length)body.analysis_refs=reportAnalysisRefs.map(ref=>({...ref}));
  return body;
}
function requestKey(cid, body) {
  return JSON.stringify([cid,body.prompt,body.intent,body.source_ids,body.revision_id,body.branch_from||null,body.report_target||null,body.analysis_refs||[],$('model-choice').value,displayedModelRevision]);
}
async function previewRequest() {
  if(editingBlocked()||current?.archived)return;
  mutation=true;busy(true);contextReview=null;$('consent').checked=false;$('context-payload').textContent='';$('context-manifest').textContent='';$('context-analyses').replaceChildren();
  try {
    const cid=await ensureConversation();
    if(reportTarget)await validateSelectedTarget();
    const body=requestBody();
    if(body.analysis_refs?.length){
      validateAnalysisDescriptors(body.analysis_refs);
      if(databaseVersion!==8)throw new Error('Back up and enable result references before previewing.');
      if(body.analysis_refs.some(ref=>!current.analyses?.some(item=>item.id===ref.analysis_id)))throw new Error('Selected result is unavailable in this conversation. Remove it or restore its original workspace.');
    }
    const key=requestKey(cid,body), preview=await api('/api/conversations/'+cid+'/preview',body);
    if(key!==requestKey(current?.id,requestBody()))throw new Error('Draft changed. Preview again.');
    if(preview.model_revision!==displayedModelRevision){await refreshModels();throw new Error('Model changed. Preview again.');}
    const analysis=await validateAnalysisPreview(preview,body,cid);
    if(key!==requestKey(current?.id,requestBody()))throw new Error('Draft changed. Preview again.');
    contextReview={cid,body,confirmation:preview.confirmation,key};
    $('context-payload').textContent=JSON.stringify(preview.prepared_payload || {messages:[...preview.history,{role:'user',content:preview.message}]},null,2);
    $('context-manifest').textContent=JSON.stringify(preview.context_manifest || {note:'Legacy workspace: back up and upgrade for project context.'},null,2);
    appendReportAnalyses($('context-analyses'),analysis.refs,analysis.analyses,analysis.explicit);
    $('context-preview').showModal();notice('Request previewed. Nothing has been sent.');
  }catch(e){notice(e.message);}finally{mutation=false;busy(false);}
}
function foundationStatus(text) { if($('foundation-status'))$('foundation-status').textContent=text; }
function renderMemory() {
  const list=$('memory-records');list.replaceChildren();
  for(const record of memoryState.records){
    const card=node('div',undefined,'memory-record');card.dataset.memoryId=record.memory_id;
    card.append(node('strong',record.admission_status+' · revision '+record.revision),node('p',record.content));
    for(const action of record.admission_status==='candidate'?['accept','revise','forget']:record.admission_status==='accepted'?['revise','retire','forget']:['forget']){
      const b=node('button',action[0].toUpperCase()+action.slice(1));
      b.onclick=()=>mutateMemory(action,record);card.append(b);
    }
    list.append(card);
  }
  if(!memoryState.records.length)list.append(node('p','No project guidance saved.','muted'));
}
async function refreshProject() {
  projectState=null;memoryState=null;
  foundationStatus('Reading project…');
  try {
    const project=await api('/api/project'), memory=await api('/api/memory');
    if(project.project_id!==memory.project_id)throw new Error('Project identity changed. Refresh before saving.');
    projectState=project;memoryState=memory;
    $('project-identity').textContent=project.project_id+' · instructions r'+project.instruction_revision+' · memory r'+project.memory_revision;
    $('project-instructions').value=project.instructions;$('memory-enabled').checked=project.memory_enabled;
    renderMemory();foundationStatus('Project loaded. Unsent context can be previewed.');
  }catch(e){$('memory-records').replaceChildren();foundationStatus(e.message+' Back up & upgrade an older workspace before using project controls.');throw e;}
}
async function foundationAction(action) {
  if(editingBlocked())return;
  foundationStatus('Working…');mutation=true;busy(true);
  try{await action();changedDraft();}catch(e){foundationStatus(e.message);}
  finally{changedDraft();mutation=false;busy(false);}
}
async function saveProject(field) {
  await foundationAction(async()=>{
    if(!projectState)throw new Error('Refresh the project before saving.');
    const body=field==='instructions'?{project_id:projectState.project_id,instruction_revision:projectState.instruction_revision,instructions:$('project-instructions').value}:{project_id:projectState.project_id,memory_revision:projectState.memory_revision,memory_enabled:$('memory-enabled').checked};
    await api('/api/project/'+field,body);
    try{await refreshProject();}catch(e){throw new Error('Project '+field+' saved, but refresh failed: '+e.message);}
    foundationStatus('Project '+field+' saved. Preview again before sending.');
  });
}
async function mutateMemory(action, record=null) {
  // Native confirmations describe actual writes; model text never triggers them.
  if(['accept','revise'].includes(action)&&!window.confirm('This is personal/project guidance, not a verified external fact. '+action+' this record?'))return;
  if(action==='forget'&&!window.confirm('Forget this live memory record? Old traces, exports and backups are historical copies and are NOT erased.'))return;
  let content=$('memory-content').value;
  if(action==='revise'){content=window.prompt('Propose revised guidance; it requires new acceptance.',record.content);if(content===null)return;}
  await foundationAction(async()=>{
    if(!memoryState)throw new Error('Refresh project memory before saving.');
    if(action==='propose'&&!$('memory-guidance').checked)throw new Error('Explicitly declare personal/project guidance before proposing.');
    const body={project_id:memoryState.project_id,store_sha256:memoryState.store_sha256};
    if(record){body.memory_id=record.memory_id;body.revision=record.revision;}
    if(['propose','accept','revise'].includes(action))body.personal_guidance=true;
    if(['propose','revise'].includes(action))body.content=content;
    if(action==='propose')body.category='project_decision';
    if(action==='forget')body.acknowledge_history=true;
    await api('/api/memory/'+action,body);
    try{await refreshProject();}catch(e){throw new Error('Memory '+action+' saved, but refresh failed: '+e.message);}
    $('memory-content').value='';$('memory-guidance').checked=false;foundationStatus('Memory '+action+' saved. Preview again before sending.');
  });
}
async function loadSummary() {
  await foundationAction(async()=>{
    if(!current)throw new Error('Open a conversation first.');
    summaryState=await api('/api/conversations/'+current.id+'/summary');summaryState.cid=current.id;
    const list=$('summary-originals');list.replaceChildren();
    for(const message of summaryState.original_messages){
      const label=node('label'),input=node('input');input.type='checkbox';input.dataset.messageId=message.id;
      label.append(input,node('span',message.role+': '+message.content));list.append(label);
    }
    $('summary-content').value=summaryState.summary?.content || '';$('summary-accept').checked=false;
    foundationStatus('Original messages loaded. Select evidence and explicitly accept a summary.');
  });
}
async function saveSummary() {
  await foundationAction(async()=>{
    if(!summaryState||summaryState.cid!==current?.id)throw new Error('Load this conversation’s originals first.');
    if(!$('summary-accept').checked)throw new Error('Explicitly accept the summary before saving.');
    const ids=new Set(Array.from($('summary-originals').querySelectorAll('input')).filter(i=>i.checked).map(i=>Number(i.dataset.messageId)));
    const refs=[];
    for(const message of summaryState.original_messages.filter(m=>ids.has(m.id))){
      const bytes=new TextEncoder().encode(message.content),digest=await crypto.subtle.digest('SHA-256',bytes);
      refs.push({message_id:message.id,run_id:message.run_id,start:0,end:Array.from(message.content).length,sha256:Array.from(new Uint8Array(digest)).map(b=>b.toString(16).padStart(2,'0')).join('')});
    }
    if(!refs.length)throw new Error('Select at least one original message.');
    const body={project_id:summaryState.project_id,revision:summaryState.summary?.revision || 0,content:$('summary-content').value,refs,accept:true};
    const saved=await api('/api/conversations/'+summaryState.cid+'/summary',body);saved.cid=summaryState.cid;summaryState=saved;
    $('summary-accept').checked=false;foundationStatus('Summary saved. Originals remain available; preview again before sending.');
  });
}
if($('project-settings')){
  $('refresh-project').onclick=()=>foundationAction(refreshProject);
  $('save-instructions').onclick=()=>saveProject('instructions');
  $('save-memory-preference').onclick=()=>saveProject('memory');
  $('propose-memory').onclick=()=>mutateMemory('propose');
  $('load-summary').onclick=loadSummary;$('save-summary').onclick=saveSummary;
  $('preview-request').onclick=previewRequest;$('close-context-preview').onclick=()=>$('context-preview').close();
}
$('composer').onsubmit=async event=>{event.preventDefault();try{
  if(mutation||opening||legacyPending||activeRun)return;
  notice();
  if(lastSubmission){await dispatchPending();return;}
  if(!$('prompt').value.trim())return;
  restoreComposerFocus=[$('prompt'),$('send'),$('consent')].includes(document.activeElement);
  if((reportTarget || report && (reportAnalysisRefs.length || databaseVersion===8)) && !contextReview){await previewRequest();return;}
  if(!$('consent').checked && !(branchFrom && !branchReview)){
    restoreComposerFocus=false;
    $('composer').classList.add('needs-consent');$('consent').focus();$('consent').scrollIntoView({block:'nearest'});
    throw new Error('Confirm sending below, then press Enter in Message or click Send.');
  }
  if(current?.archived)throw new Error('Restore this conversation before sending.');
  if(reportTarget){
    if(!canTargetVersion(reportTarget.version_id))throw new Error('The selected report target is stale or unavailable. Choose the latest active version or leave the target.');
    if(!(databaseVersion>=6))throw new Error('Back up and enable block revisions before sending this target.');
    if(!contextReview){await previewRequest();return;}
  }
  if(contextReview){
    if(!$('consent').checked)throw new Error('Review the preview and confirm sending before dispatch.');
    if(contextReview.key!==requestKey(current?.id,requestBody())){changedDraft();throw new Error('Draft changed. Preview and confirm again.');}
    lastSubmission={cid:contextReview.cid,body:contextReview.body,confirmation:contextReview.confirmation};
    sessionStorage.setItem(receiptKey,JSON.stringify(lastSubmission));contextReview=null;
    await dispatchPending();return;
  }
  // Capture every content/consent dependency before creating a conversation.
  const body={prompt:$('prompt').value,intent:report?'report':'chat',source_ids:[...selected],revision_id:revision,request_id:crypto.randomUUID(),consent:true};
  if(branchFrom)body.branch_from=branchFrom;
  const displayedModel=$('model').textContent, displayedProvider=$('provider').textContent, displayedProfile=$('model-choice').value, modelRevision=displayedModelRevision;
  const reviewingBranch=Boolean(branchFrom && !branchReview && !contextReview);
  mutation=true;busy(true);
  const cid=await ensureConversation();
  if((!$('consent').checked && !reviewingBranch) || body.prompt!==$('prompt').value || body.intent!==(report?'report':'chat') || body.revision_id!==revision || (body.branch_from||null)!==branchFrom || JSON.stringify(body.source_ids)!==JSON.stringify([...selected]))
    throw new Error('The draft changed. Review and confirm it again.');
  const preview=await api('/api/conversations/'+cid+'/preview',body);
  if((preview.model_revision!==undefined && modelRevision!==preview.model_revision) || (preview.profile!==undefined && preview.profile!==displayedProfile) || preview.model!==displayedModel || new URL(preview.provider).origin!==displayedProvider){$('consent').checked=false;await refreshModels();throw new Error('Model changed in another client. Review and confirm again.');}
  if((!$('consent').checked && !reviewingBranch) || body.prompt!==$('prompt').value || body.intent!==(report?'report':'chat') || body.revision_id!==revision || (body.branch_from||null)!==branchFrom || JSON.stringify(body.source_ids)!==JSON.stringify([...selected]))throw new Error('The draft changed. Review and confirm it again.');
  if(branchFrom){
    const key=JSON.stringify([cid,body.prompt,body.intent,body.source_ids,body.revision_id,body.branch_from,preview.history,preview.message,preview.profile,preview.model_revision,preview.model,preview.provider]);
    if(branchReview!==key){
      branchReview=key;$('branch-history').textContent=preview.history.map(m=>m.role+': '+m.content).join('\n\n') || '(No earlier history.)';
      $('branch-message').textContent=preview.message;$('branch-preview').hidden=false;$('consent').checked=false;
      notice('Review the exact branch history and message below, then confirm sending. Nothing has been sent.');return;
    }
  }
  lastSubmission={cid,body,confirmation:preview.confirmation};sessionStorage.setItem(receiptKey,JSON.stringify(lastSubmission));await dispatchPending();
}catch(e){notice(e.message);}finally{mutation=false;busy(Boolean(activeRun||lastSubmission));if(!activeRun && !lastSubmission)focusComposer();}};
$('stop').onclick=()=>api('/api/runs/'+activeRun+'/stop',{}).catch(e=>notice(e.message));
$('new-chat').onclick=()=>{
  closeAnalysis();closeCsv();if(editingBlocked())return;saveDraft();current=null;restoreDraft();renderWelcome();$('sources').replaceChildren(node('p','Add files to give your work a starting point.','empty-note'));$('artifacts').replaceChildren(node('p','Finished reports appear here.','empty-note'));renderAnalyses();updateDocumentCount();closeNavigation();$('rename').textContent='New conversation';$('archive').hidden=true;notice();renderList();busy(false);$('prompt').focus();};
$('archive').onclick=async()=>{if(!current||editingBlocked())return;mutation=true;busy(true);try{
  saveDraft();const cid=current.id;
  renderConversation(await api('/api/conversations/'+cid+'/archive',{archived:!current.archived}));
  $('show-archived').checked=current.archived;await refreshList();await searchMessages();$('consent').checked=false;
}catch(e){notice(e.message);}finally{mutation=false;busy(false);}};
$('show-archived').onchange=async()=>{try{await refreshList();await searchMessages();}catch(e){notice(e.message);}};
$('upgrade').onclick=async()=>{if(editingBlocked())return;mutation=true;busy(true);try{const result=await api('/api/upgrade',{});$('upgrade').hidden=true;databaseVersion=result.database_version || 5;renderReportTarget();changedDraft();if($('project-settings'))await refreshProject();notice(result.upgraded?'Workspace upgraded. A verified backup was saved in the private workspace.':'Workspace is already current.');}catch(e){notice(e.message);}finally{mutation=false;busy(false);}};
$('prompt').oninput=changedDraft;
$('prompt').addEventListener('compositionstart',()=>{composing=true;});
$('prompt').addEventListener('compositionend',()=>{composing=false;});
$('prompt').onkeydown=event=>{
  if(event.key!=='Enter' || event.shiftKey || event.ctrlKey || event.metaKey || event.altKey || event.isComposing || composing || event.keyCode===229)return;
  event.preventDefault();
  if(event.repeat || editingBlocked() || current?.archived || !$('prompt').value.trim())return;
  $('composer').requestSubmit();
};
$('consent').onchange=()=>{$('composer').classList.remove('needs-consent');};
window.addEventListener('resize',resizePrompt);
$('rename').onclick=()=>{
  if(!current||editingBlocked()||current.archived)return;
  renameTarget=current.id;$('rename-title').value=current.title;$('rename-error').textContent='';
  $('rename-dialog').showModal();$('rename-title').focus();$('rename-title').select();
};
$('rename-cancel').onclick=()=>{if(!renameSaving)$('rename-dialog').close();};
$('rename-dialog').oncancel=event=>{if(renameSaving)event.preventDefault();};
$('rename-dialog').onclose=()=>{
  renameTarget=null;$('rename-title').value='';$('rename-error').textContent='';$('rename').focus();
};
$('rename-title').oninput=()=>{$('rename-error').textContent='';};
$('rename-form').onsubmit=async event=>{
  event.preventDefault();
  if(renameSaving||editingBlocked())return;
  const cid=renameTarget,title=$('rename-title').value;
  const error=message=>{$('rename-error').textContent=message;$('rename-title').focus();};
  if(!cid||current?.id!==cid||current.archived){error('Reopen the conversation before renaming it.');return;}
  if(!title.trim()){error('Title must not be empty.');return;}
  if(new TextEncoder().encode(title).length>240){error('Title must be at most 240 UTF-8 bytes.');return;}
  renameSaving=true;mutation=true;busy(true);
  for(const id of ['rename-title','rename-save','rename-cancel'])$(id).disabled=true;
  $('rename-save').textContent='Saving…';$('rename-error').textContent='';
  try{
    renderConversation(await api('/api/conversations/'+cid+'/rename',{title}));
    $('rename-dialog').close();notice('Conversation title saved.');
    try{await refreshList();await searchMessages({throwOnError:true});}
    catch(e){notice('Conversation title saved. List or search refresh failed: '+e.message);}
  }catch(e){error(e.message);}
  finally{
    renameSaving=false;mutation=false;busy(false);
    for(const id of ['rename-title','rename-save','rename-cancel'])$(id).disabled=false;
    $('rename-save').textContent='Save';
    ($('rename-dialog').open?$('rename-title'):$('rename')).focus();
  }
};
$('search').oninput=()=>{++searchSequence;clearTimeout(searchTimer);searchTimer=setTimeout(searchMessages,160);};$('report-toggle').onclick=()=>{if(editingBlocked()||current?.archived)return;setReport(!report);changedDraft();};
bindWelcome();
$('upload').onchange=async()=>{
  if(editingBlocked()||current?.archived)return;
  const files=Array.from($('upload').files),saved=[];let cid=null,error='';
  changedDraft();mutation=true;busy(true);
  try{
    try{
      cid=await ensureConversation();
      for(const file of files){
        if(file.size>12*1024)throw new Error('Each source must be at most 12 KiB.');
        const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
        const source=await api('/api/conversations/'+cid+'/sources',{name:file.name,text});saved.push(source.id);
      }
    }catch(e){error=e.message;}
    if(saved.length){
      try{
        const conversation=await api('/api/conversations/'+cid);
        if(!saved.every(id=>conversation.sources.some(source=>source.id===id)))throw new Error('Saved material could not be verified. Reopen this conversation.');
        for(const id of saved)selected.add(id);
        renderConversation(conversation);openMaterials();
      }catch(e){error=(error?error+' ':'')+'Files were saved, but material refresh failed: '+e.message;}
    }
    if(error){notice(error);if($('materials-panel').open)documentNotice(error);}
  }finally{$('upload').value='';changedDraft();mutation=false;busy(false);}
};
$('csv-close').onclick=closeCsv;
$('csv-dialog').addEventListener('cancel',closeCsv);
$('csv-dialog').addEventListener('close',()=>{if(!$('csv-dialog').open)closeCsv();});
$('csv-reload').onclick=()=>loadCsv();
$('csv-apply').onclick=applyCsvSelection;
$('csv-review-open').onclick=reviewCsv;
$('csv-run').onclick=runCsv;
$('csv-add-step').onclick=addCsvStep;
for(const id of ['csv-columns','csv-start','csv-end','csv-op-column','csv-op-columns','csv-op-value','csv-sort-descending','csv-group-value','csv-chart-x','csv-chart-y','csv-chart-unit']) {
  $(id).oninput=invalidateCsvReview;$(id).onchange=invalidateCsvReview;
}
$('csv-op').onchange=()=>{invalidateCsvReview();renderCsvOperation();};
$('csv-op-comparison').onchange=()=>{invalidateCsvReview();renderCsvOperation();};
$('csv-chart-kind').onchange=()=>{invalidateCsvReview();$('csv-chart-fields').hidden=$('csv-chart-kind').value==='none';};
$('csv-sort-add').onclick=()=>{
  const work=csvWorkbench;if(!work || work.working)return;invalidateCsvReview();
  try {
    const column=csvIndex($('csv-op-column').value,csvSchema(work).headers.length);
    if(work.sortKeys.some(key=>key.column===column))throw new Error('Each sort key must use a distinct current column.');
    work.sortKeys.push({column,descending:$('csv-sort-descending').checked});renderCsvOperation();
  }catch(error){$('csv-status').textContent=error.message;}
};
$('analysis-upgrade').onclick=async()=>{
  const work=csvWorkbench;if(!work || work.working || editingBlocked() || current?.archived || ![5,6].includes(databaseVersion))return;
  mutation=true;busy(true);renderCsvWorkbench();
  try {
    const result=await api('/api/analysis-upgrade',{});
    if(result.database_version!==7)throw new Error('CSV workspace upgrade was not confirmed.');
    databaseVersion=7;renderReportTarget();
    if(csvWorkbench===work)$('csv-status').textContent='CSV calculations enabled. A verified pre-upgrade backup was saved. Review the exact recipe before running.';
  }catch(error){if(csvWorkbench===work)$('csv-status').textContent=error.message;}
  finally{mutation=false;busy(false);if(csvWorkbench===work)renderCsvWorkbench();}
};
for(const prefix of ['analysis','csv']) {
  $(prefix+'-recover').onclick=()=>recoverAnalysis();
  $(prefix+'-recalculate').onclick=()=>recoverAnalysis(true);
}
$('analysis-close').onclick=closeAnalysis;
$('analysis-dialog').addEventListener('cancel',closeAnalysis);
$('analysis-dialog').addEventListener('close',()=>{if(!$('analysis-dialog').open)closeAnalysis();});
$('analysis-chart-load').onclick=loadAnalysisChart;
$('analysis-export-preview').onclick=previewAnalysisExport;
$('analysis-export-download').onclick=downloadAnalysisExport;
$('close-material').onclick=closeMaterial;
$('material-preview').addEventListener('cancel',closeMaterial);
$('close-preview').onclick=closeReportPreview;
$('report-preview').addEventListener('cancel',closeReportPreview);
$('report-preview').addEventListener('close',()=>{if(!$('report-preview').open)closeReportPreview();});
$('report-document-open').onclick=openReportDocument;
$('report-preview').onkeydown=event=>{
  if(event.key!=='Tab')return;
  const controls=[...$('report-preview').querySelectorAll('button, summary, a[href], [tabindex="0"]')]
    .filter(control=>!control.disabled && control.getClientRects().length);
  const first=controls[0],last=controls[controls.length-1];
  if(event.shiftKey && document.activeElement===first){event.preventDefault();last?.focus();}
  else if(!event.shiftKey && document.activeElement===last){event.preventDefault();first?.focus();}
};
function showLegacyReceipt() {
  busy(true);notice('An older unbound request record is saved in this tab. Check its receipt before sending anything else. It will not be replayed.');
  const recover=node('button','Check saved receipt');
  recover.onclick=async()=>{if(mutation)return;mutation=true;busy(true);try{
    const saved=JSON.parse(sessionStorage.getItem('pocketchat.pending-request.v1')||'null');
    if(!saved || !/^[a-zA-Z0-9_-]{3,80}$/.test(saved.cid) || !saved.body || typeof saved.body.request_id!=='string')throw new Error('The old request record cannot be verified.');
    const conversation=await api('/api/conversations/'+saved.cid);
    let receipt=null;
    for(const run of conversation.runs){
      const status=await api('/api/runs/'+run.id);
      if(status.request_id===saved.body.request_id){receipt=status;break;}
    }
    const wire={prompt:saved.body.prompt,intent:saved.body.intent,source_ids:saved.body.source_ids,revision_id:saved.body.revision_id};
    const actual=receipt?.request?.wire;
    if(!receipt || receipt.conversation_id!==saved.cid || !actual || actual.prompt!==wire.prompt || actual.intent!==wire.intent || actual.revision_id!==wire.revision_id || JSON.stringify(actual.source_ids)!==JSON.stringify(wire.source_ids))
      throw new Error('No matching saved receipt was found in this workspace. No request was sent.');
    sessionStorage.setItem(receiptKey,JSON.stringify(saved));sessionStorage.removeItem('pocketchat.pending-request.v1');
    legacyPending=false;saveDraft();current=conversation;restoreDraft();renderConversation(conversation);lastSubmission=saved;watch(receipt.id);
  }catch(e){showLegacyReceipt();$('notice').prepend(node('p',e.message));}finally{mutation=false;busy(false);}};
  const discard=node('button','Discard old tab record');
  discard.onclick=()=>{if(mutation)return;if(!window.confirm('Remove only this tab record? Check the old workspace first; an unknown request must not be sent again.'))return;sessionStorage.removeItem('pocketchat.pending-request.v1');legacyPending=false;notice('Old tab record removed. No request was sent.');busy(false);};
  $('notice').append(' ',recover,' ',discard);
}
async function refreshModels() {
  const result=await api('/api/models'), choice=$('model-choice');
  choice.replaceChildren();
  for(const model of result.items){
    const option=node('option',model.profile+' · '+model.model);option.value=model.profile;
    choice.append(option);
  }
  choice.value=result.selected || '';displayedModelRevision=result.revision ?? null;
  const selectedModel=result.items.find(model=>model.profile===result.selected);
  $('model').textContent=selectedModel?.model || 'No model selected';
  $('provider').textContent=selectedModel?.provider ? new URL(selectedModel.provider).origin : 'the configured provider';
}
$('model-choice').onchange=async()=>{
  if(editingBlocked())return;
  const profile=$('model-choice').value;changedDraft();mutation=true;busy(true);
  try{await api('/api/models',{profile});await refreshModels();notice('Model changed for new requests. Review and confirm before sending.');}
  catch(e){notice(e.message);await refreshModels().catch(()=>{});}
  finally{mutation=false;busy(false);}
};
async function boot() {
  const data=await api('/api/bootstrap'); csrf=data.csrf;
  receiptKey='pocketchat.pending-request.v2:'+data.workspace_id;
  draftPrefix='pocketchat.draft.v1:'+data.workspace_id+':browser:';
  viewKey=draftPrefix+'current';
  $('model').textContent=data.model || 'No model selected';
  $('provider').textContent=data.provider ? new URL(data.provider).origin : 'the configured provider';
  await refreshModels();
  databaseVersion=data.database_version;$('upgrade').hidden=![2,3,4].includes(databaseVersion);renderReportTarget();
  if($('project-settings'))await refreshProject().catch(()=>{}); $('connect').close(); await refreshList();
  let saved=null, lastView=null;
  try { saved=JSON.parse(sessionStorage.getItem(receiptKey)||'null');lastView=sessionStorage.getItem(viewKey); }
  catch { notice('Saved browser state could not be read. No message was sent.'); }
  legacyPending=Boolean(sessionStorage.getItem('pocketchat.pending-request.v1'));
  if(saved){lastSubmission=saved;current=await api('/api/conversations/'+saved.cid);restoreDraft();renderConversation(current);uncertainSubmission(new Error('A previous request needs receipt recovery.'));}
  else if(lastView==='new'){restoreDraft();busy(false);}
  else if(lastView && !legacyPending){await openConversation(lastView);}
  else if(conversations.length && !legacyPending)await openConversation(conversations[0].id);
  else {restoreDraft();busy(false);}
  if(legacyPending && !saved)showLegacyReceipt();
}
$('connect-button').onclick=async event=>{event.preventDefault();try{await api('/api/login',{token:$('token').value});$('token').value='';await boot();}catch(e){$('connect-error').textContent=e.message;}};
busy(true);
(async()=>{try{const token=location.hash.slice(1);if(token){history.replaceState(null,'',location.pathname);await api('/api/login',{token});}await boot();}catch(e){$('connect-error').textContent=e.message;$('connect').showModal();}})();
window.addEventListener('beforeunload',()=>{saveDraft();if(polling)clearTimeout(polling);clearTimeout(searchTimer);});
