const el = id => document.getElementById(id);
const filters = [
  ['grade', 'Grade'], ['subject', 'Subject'], ['difficulty', 'Difficulty'],
  ['reasoning_type', 'Reasoning'], ['chapter_id', 'Chapter'],
];
let packet, reviewer, active, edit, pageId;
let filtered = [], pageLabels = {};
let timer, dirty = false, generation = 0, writes = Promise.resolve();
const localKey = 'smarted-review-session';
const recoveryKey = () => localKey + ':' + reviewer + ':' + active.query_id;
const saveSession = () => sessionStorage.setItem(localKey, JSON.stringify({reviewer, id: active?.query_id}));

async function api(path, body, method = 'POST') {
  const response = await fetch('/api/' + path, body ? {
    method, headers: {'Content-Type': 'application/json', 'X-SmartEd-Review': '1'},
    body: JSON.stringify(body),
  } : {});
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check the form values.');
  return data;
}

function alert(message = '') {
  el('alert').textContent = message;
  el('alert').hidden = !message;
}

function option(value, label) {
  const item = document.createElement('option');
  item.value = value;
  item.textContent = label;
  return item;
}

function progress() {
  const decisions = Object.values(packet.reviews).filter(row => row.decision !== 'draft');
  el('progress').textContent = decisions.length + ' of ' + packet.questions.length + ' decided';
  el('meter').max = packet.questions.length;
  el('meter').value = decisions.length;
  const totals = {};
  for (const row of packet.questions) {
    const key = row.grade + ' ' + row.subject;
    const counts = totals[key] ||= [0, 0];
    counts[1]++;
    if (['approve', 'correct'].includes(packet.reviews[row.query_id]?.decision)) counts[0]++;
  }
  el('coverage').replaceChildren(...Object.entries(totals).map(([key, counts]) => {
    const line = document.createElement('div');
    line.textContent = key + ' ' + counts[0] + '/' + counts[1] + ' accepted';
    return line;
  }));
}

function renderQueue() {
  const term = el('search').value.trim().toLowerCase();
  filtered = packet.questions.filter(row => (!term || (row.query + ' ' + row.query_id).toLowerCase().includes(term))
    && filters.every(([name]) => !el('filter-' + name).value || String(row[name]) === el('filter-' + name).value));
  el('queue').replaceChildren(...filtered.map(row => {
    const button = document.createElement('button');
    const decision = packet.reviews[row.query_id]?.decision;
    button.textContent = (decision && decision !== 'draft' ? '[' + decision + '] ' : '') + row.query;
    button.title = row.query;
    if (active?.query_id === row.query_id) button.setAttribute('aria-current', 'true');
    button.onclick = () => selectQuestion(row);
    return button;
  }));
  const index = filtered.indexOf(active);
  el('position').textContent = (index >= 0 ? index + 1 : '–') + ' / ' + filtered.length + ' in queue';
  el('previous').disabled = index <= 0;
  el('next').disabled = index < 0 ? !filtered.length : index >= filtered.length - 1;
}

function showPage(id) {
  pageId = id;
  el('page').hidden = !id;
  el('empty-page').hidden = !!id;
  el('annotation').hidden = !id;
  if (!id) {
    el('page-meta').textContent = '';
    el('page').removeAttribute('src');
    return;
  }
  const page = pageLabels[id];
  el('page-meta').textContent = page
    ? page.chapter_title + ' · Printed ' + page.printed_page + ' · PDF page ' + page.physical_pdf_page
    : 'Eligible source page';
  el('page').src = '/api/page/' + encodeURIComponent(active.query_id) + '/' + id;
  const judgment = edit.judgments.find(row => row.page_id === id);
  el('label').value = judgment?.label || 'unjudged';
  el('locator').value = judgment?.locator || '';
  el('negative').checked = judgment?.hard_negative || false;
  el('negative').disabled = el('label').value !== 'irrelevant';
}

function previewEquation(text) {
  const parts = text.split(/([_^](?:\{[-+a-zA-Z0-9]+\}|[-+a-zA-Z0-9]+))/g);
  el('equation').replaceChildren(...parts.map((part, index) => {
    if (index % 2 === 0) return document.createTextNode(part);
    const script = document.createElement(part[0] === '^' ? 'sup' : 'sub');
    script.textContent = part.slice(1).replace(/[{}]/g, '');
    return script;
  }));
}

async function selectQuestion(row) {
  if (!row || !await persist()) return;
  active = row;
  pageLabels = {};
  const last = packet.reviews[row.query_id];
  edit = last ? structuredClone(last) : {
    revision: 0, decision: 'draft', expected_answer: row.expected_answer, answerability: row.answerability,
    notes: '', judgments: [],
  };
  try {
    const recovery = JSON.parse(sessionStorage.getItem(recoveryKey()) || 'null');
    if (recovery?.revision === edit.revision) {
      edit = recovery;
      dirty = true;
    }
  } catch {}
  el('question').textContent = row.query;
  el('context').textContent = 'Class ' + row.grade + ' · ' + row.subject + ' · '
    + packet.chapters[row.chapter_id] + ' · ' + row.difficulty + ' · ' + row.reasoning_type.replace('_', ' ');
  el('diagram').hidden = !row.has_image;
  if (row.has_image) el('diagram').src = '/api/diagram/' + encodeURIComponent(row.query_id);
  else el('diagram').removeAttribute('src');
  el('answer').value = edit.expected_answer;
  previewEquation(edit.expected_answer);
  el('answerability').value = edit.answerability;
  el('notes').value = edit.notes;
  el('status').textContent = dirty ? 'Recovered unsaved edits' : last ? last.decision + ' saved' : 'No review yet';
  const chapters = Object.keys(packet.chapters).filter(key => key.startsWith(row.grade + '-' + row.subject.toLowerCase() + '-'));
  el('chapter').replaceChildren(...chapters.map(key => option(key, packet.chapters[key])));
  el('chapter').value = row.chapter_id;
  el('candidate').replaceChildren(option('', 'Choose a suggested page'));
  el('chapter-page').replaceChildren(option('', 'Choose a textbook page'));
  showPage('');
  saveSession();
  renderQueue();
  renderJudged();
  el('question').focus();
  // Resolve labels through the current question's approved catalog scope.
  const questionId = row.query_id;
  for (const chapter of chapters) {
    let pages;
    try { pages = await api('pages/' + encodeURIComponent(questionId) + '?chapter=' + encodeURIComponent(chapter)); }
    catch (error) { alert(error.message); return; }
    if (active.query_id !== questionId) return;
    for (const page of pages) pageLabels[page.page_id] = page;
    if (chapter === el('chapter').value) fillChapterPages();
  }
  el('candidate').replaceChildren(option('', 'Choose a suggested page'), ...row.candidate_ids.filter(id => pageLabels[id]).map(id => {
    const page = pageLabels[id];
    return option(id, page.chapter_title + ' · ' + page.printed_page);
  }));
  if (!pageId && el('candidate').options.length > 1) {
    el('candidate').selectedIndex = 1;
    showPage(el('candidate').value);
  }
  renderJudged();
}

function fillChapterPages() {
  const chapter = packet.chapters[el('chapter').value];
  el('chapter-page').replaceChildren(option('', 'Choose a textbook page'),
    ...Object.values(pageLabels).filter(page => page.chapter_title === chapter).map(page => option(
      page.page_id, 'Printed ' + page.printed_page + ' · PDF ' + page.physical_pdf_page)));
}

function renderJudged() {
  el('judged').replaceChildren(...edit.judgments.filter(row => row.label !== 'unjudged').map(row => {
    const button = document.createElement('button');
    const page = pageLabels[row.page_id];
    button.textContent = (page ? page.chapter_title + ' ' + page.printed_page : 'Evidence') + ' · ' + row.label;
    button.onclick = () => showPage(row.page_id);
    return button;
  }));
}

function changed(resetDecision = true) {
  if (!edit) return;
  if (resetDecision) edit.decision = 'draft';
  dirty = true;
  generation++;
  sessionStorage.setItem(recoveryKey(), JSON.stringify(edit));
  el('status').textContent = 'Unsaved edits';
  clearTimeout(timer);
  timer = setTimeout(persist, 450);
}

function persist() {
  clearTimeout(timer);
  writes = writes.then(async () => {
    if (!edit || !dirty) return true;
    const stamp = generation;
    const payload = structuredClone(edit);
    try {
      const result = await api('review/' + encodeURIComponent(active.query_id) + '?reviewer=' + encodeURIComponent(reviewer),
        payload, 'PUT');
      edit.revision = result.revision;

      packet.reviews[active.query_id] = {...payload, ...result};
      dirty = generation !== stamp;
      if (dirty) sessionStorage.setItem(recoveryKey(), JSON.stringify(edit));
      else sessionStorage.removeItem(recoveryKey());
      el('status').textContent = dirty ? 'Unsaved edits' : payload.decision + ' saved';
      alert();
      progress();
      renderQueue();
      return !dirty;
    } catch (error) {
      el('status').textContent = 'Save failed';
      alert(error.message);
      return false;
    }
  });
  return writes;
}

function editPage() {
  if (!pageId) return;
  if (el('label').value !== 'irrelevant') el('negative').checked = false;
  el('negative').disabled = el('label').value !== 'irrelevant';
  const item = {page_id: pageId, label: el('label').value, locator: el('locator').value,
    hard_negative: el('negative').checked};
  edit.judgments = edit.judgments.filter(row => row.page_id !== pageId);
  if (item.label !== 'unjudged' || item.locator) edit.judgments.push(item);
  renderJudged();
  changed();
}

async function openSession(event) {
  event?.preventDefault();
  if (!await persist()) return;
  try {
    const name = el('reviewer').value.trim().toLowerCase();
    const loaded = await api('packet?reviewer=' + encodeURIComponent(name));
    const previous = JSON.parse(sessionStorage.getItem(localKey) || 'null');
    reviewer = name;
    packet = loaded;
    edit = active = null;
    el('lab').hidden = false;
    el('search').value = '';
    el('filters').replaceChildren(...filters.map(([key, title]) => {
      const wrapper = document.createElement('label');
      const select = document.createElement('select');
      select.id = 'filter-' + key;
      const values = [...new Set(packet.questions.map(row => row[key]))].sort();
      select.append(option('', 'All'), ...values.map(value => option(
        value, key === 'chapter_id' ? packet.chapters[value] : value)));
      select.onchange = renderQueue;
      wrapper.append(title, select);
      return wrapper;
    }));
    progress();
    await selectQuestion(packet.questions.find(row => previous?.reviewer === name && row.query_id === previous.id)
      || packet.questions[0]);
  } catch (error) { alert(error.message); }
}

el('session').onsubmit = openSession;
el('open-session').disabled = false;
el('page').onerror = () => {
  if (!pageId) return;
  el('page').hidden = true;
  el('empty-page').textContent = 'This page could not be rendered. Check the verified local source file.';
  el('empty-page').hidden = false;
};
el('search').oninput = renderQueue;
el('previous').onclick = () => selectQuestion(filtered[filtered.indexOf(active) - 1]);
el('next').onclick = () => selectQuestion(filtered[filtered.indexOf(active) + 1]);
el('candidate').onchange = () => showPage(el('candidate').value);
el('chapter').onchange = fillChapterPages;
el('chapter-page').onchange = () => showPage(el('chapter-page').value);
for (const key of ['label', 'locator', 'negative']) el(key).oninput = editPage;
for (const [id, field] of [['answer', 'expected_answer'], ['answerability', 'answerability'], ['notes', 'notes']]) {
  el(id).oninput = () => {
    edit[field] = el(id).value;
    previewEquation(edit.expected_answer);
    changed();
  };
}
for (const button of document.querySelectorAll('[data-decision]')) {
  button.onclick = () => { edit.decision = button.dataset.decision; changed(false); persist(); };
}
el('export').onsubmit = async event => {
  event.preventDefault();
  if (!await persist()) return;
  const second = el('second').value.trim();
  try {
    const result = await api('export', {version: el('version').value, reviewers: second ? [reviewer, second] : [reviewer]});
    const accepted = result.splits.validation?.rows || 0;
    el('export-status').textContent = result.independent_reviews.rows + ' review records archived. '
      + accepted + ' validated for scoring and ' + result.adjudication_queue_rows
      + ' queued for adjudication. ' + result.local_path;
  } catch (error) { alert(error.message); }
};
document.addEventListener('keydown', event => {
  if (!active) return;
  if (event.altKey && ['ArrowLeft', 'ArrowRight'].includes(event.key)) {
    event.preventDefault();
    el(event.key === 'ArrowLeft' ? 'previous' : 'next').click();
  }
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
    event.preventDefault(); persist();
  }
});
const savedSession = JSON.parse(sessionStorage.getItem(localKey) || 'null');
if (savedSession?.reviewer) {
  el('reviewer').value = savedSession.reviewer;
  openSession();
}

