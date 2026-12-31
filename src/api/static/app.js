import {animateView, restorePageScroll, startScrolling, stopScrollMomentum} from './scrolling.js?v=2';
import {bindBookshelves} from './bookshelf.js?v=3';
import {createBookReader} from './reader.js?v=4';

const main = document.querySelector('#main');
const dialog = document.querySelector('#dialog');
const dialogContent = document.querySelector('#dialog-content');
const topbar = document.querySelector('.topbar');
const menuToggle = document.querySelector('.menu-toggle');
const gradeControl = document.querySelector('.grade-control');
const gradeOptions = gradeControl.querySelectorAll('[data-action="grade"]');
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
const subjects = ['Physics', 'Chemistry', 'Mathematics'];
const subjectIcons = { Physics: '∿', Chemistry: '⌬', Mathematics: 'π' };
const titles = { home: 'Overview', learn: 'Study library', lesson: 'Study library', practice: 'Practice', quiz: 'Practice', tutor: 'Ask tutor', progress: 'Progress', revision: 'Revision' };
const prompts = {
  11: { Physics: ['How does acceleration change velocity?', 'Explain the net work and kinetic energy relationship.'], Chemistry: ['What is the difference between Q and K in equilibrium?', 'How do I calculate moles from mass?'], Mathematics: ['How do functions and relations differ?', 'How do I find the slope of a straight line?'] },
  12: { Physics: ['Explain the steps for resistors in parallel.', 'How does a converging lens form an image?'], Chemistry: ['What is the difference between molarity and molality?', 'How does the rate law determine reaction order?'], Mathematics: ['How do I multiply matrices?', 'When does differentiability imply continuity?'] },
};
const state = { profile: null, authenticated: false, features: {}, grade: 11, chapters: [], progress: null, scope: 'Physics', epoch: 0, backdropPaused: false };
let renderedHash;
let disposeLibrary;
let readerPassage;
const reader = createBookReader({
  api,
  authenticated: () => state.authenticated,
  aiAvailable: () => state.features.ai,
  notes: chapter => navigate(`lesson/${segment(chapter)}`),
  ask: async passage => {
    readerPassage = passage;
    const path = `tutor/${passage.subject}/${segment(passage.chapter)}`;
    if (state.grade === passage.grade) navigate(path);
    else {
      history.replaceState(null, '', `#${path}`);
      try { await setGrade(passage.grade); }
      catch (error) { toast(error.message); }
    }
  },
});
let backdropVisible = false;
let backdropVideo;
let backdropFadeTimer;
const backdropObserver = new IntersectionObserver(entries => {
  const hero = main.querySelector('.hero');
  const current = entries.find(entry => entry.target === hero);
  if (!current) return;
  backdropVisible = current.isIntersecting;
  syncBackdrop();
});

function setMenu(open, restoreFocus = false) {
  topbar.toggleAttribute('data-menu-open', open);
  menuToggle.setAttribute('aria-expanded', String(open));
  if (open) topbar.querySelector('.nav a').focus();
  else if (restoreFocus) menuToggle.focus();
}

function closeGradeControl(restoreFocus = false) {
  if (!gradeControl.open) return;
  gradeControl.open = false;
  if (restoreFocus) gradeControl.querySelector('summary').focus();
}

function pauseBackdrops() {
  clearTimeout(backdropFadeTimer);
  main.querySelectorAll('.hero-art').forEach(video => video.pause());
}

function syncBackdrop() {
  const scene = document.documentElement.dataset.theme === 'light' ? 'day' : 'night';
  const video = main.querySelector(`.hero-art[data-scene="${scene}"]`);
  if (!video) return;
  if (reduceMotion.matches) {
    pauseBackdrops();
    main.querySelectorAll('.hero-art[src]').forEach(media => {
      media.removeAttribute('src');
      media.load();
    });
    backdropVideo = undefined;
    return;
  }
  if (!backdropVisible || document.hidden) {
    pauseBackdrops();
    return;
  }

  const control = main.querySelector('.backdrop-control');
  if (backdropVideo !== video) {
    const previous = backdropVideo;
    backdropVideo = video;
    clearTimeout(backdropFadeTimer);
    if (previous?.hasAttribute('src')) {
      if (!video.hasAttribute('src')) {
        video.preload = 'metadata';
        video.src = video.dataset.src;
      }
      const align = () => {
        video.onloadedmetadata = null;
        if (video === backdropVideo) video.currentTime = previous.currentTime;
      };
      if (video.readyState >= HTMLMediaElement.HAVE_METADATA) align();
      else video.onloadedmetadata = align;
      // The outgoing footage can keep playing while the theme timeline crossfades it.
      backdropFadeTimer = setTimeout(() => previous.pause(), 520);
    }
    control.hidden = Boolean(video.error);
  }
  if (state.backdropPaused) {
    pauseBackdrops();
    return;
  }
  if (!video.hasAttribute('src')) video.src = video.dataset.src;
  video.play().catch(error => {
    if (error.name === 'AbortError' || video !== backdropVideo || !video.isConnected || reduceMotion.matches || !backdropVisible || document.hidden) return;
    if (video.error) control.hidden = true;
    else {
      state.backdropPaused = true;
      control.textContent = 'Play backdrop';
    }
  });
}

const esc = (input) => String(input ?? '').replace(/[&<>"']/g, (character) => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[character]));
const segment = (value) => encodeURIComponent(value);
const plural = (value, word) => `${value} ${word}${value === 1 ? '' : 's'}`;
const link = (label, href, kind = '') => `<a class="button ${kind}" href="${esc(href)}">${esc(label)}</a>`;
const subjectIcon = (subject) => `<span class="subject-icon" aria-hidden="true">${subjectIcons[subject] || '✦'}</span>`;
const heading = (title, description = '', label = '') => `<header class="page-heading">${label ? `<div class="eyebrow">${esc(label)}</div>` : ''}<h1>${esc(title)}</h1>${description ? `<p>${esc(description)}</p>` : ''}</header>`;
const formatDate = (value) => new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(new Date(`${value}T00:00:00Z`));

async function api(path, options = {}) {
  const payload = options.body;
  const isForm = payload instanceof FormData;
  const response = await fetch(`/api${path}`, { method: options.method || 'GET',
    headers: payload && !isForm ? {'Content-Type': 'application/json'} : undefined,
    body: payload && !isForm ? JSON.stringify(payload) : payload,
    keepalive: options.keepalive });
  const result = await response.json();
  if (!response.ok) {
    const message = typeof result.detail === 'string' ? result.detail : result.detail?.[0]?.msg;
    throw new Error(message || 'SmartEd could not complete that request.');
  }
  return result;
}

function errorBox(message) { return `<p class="error" role="alert">${esc(message)}</p>`; }

let toastTimer;
function toast(message) {
  const target = document.querySelector('#toast');
  target.textContent = message;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { target.textContent = ''; }, 4200);
}

function route() {
  const [page, detail, extra] = location.hash.slice(1).split('/');
  try { return [Object.hasOwn(titles, page) ? page : 'home', decodeURIComponent(detail || ''), decodeURIComponent(extra || '')]; }
  catch { return ['home', '', '']; }
}

function navigate(path) {
  if (location.hash === `#${path}`) render();
  else location.hash = path;
}

function subjectCards() {
  return `<div class="subject-grid">${state.progress.subjects.map(({subject, chapters}) => `<a href="#learn/${subject}" class="card subject-card ${subject.toLowerCase()}"><div class="subject-row">${subjectIcon(subject)}<span class="arrow" aria-hidden="true">↗</span></div><h3>${subject}</h3><p>${plural(chapters, 'chapter')}</p></a>`).join('')}</div>`;
}

function weeklyActivity() {
  const max = Math.max(1, ...state.progress.week.map(day => day.count));
  return `<div class="bars" aria-label="Questions in submitted quizzes over the last seven days">${state.progress.week.map(day => {
    const weekday = new Intl.DateTimeFormat('en-IN', {weekday:'short', timeZone:'UTC'}).format(new Date(`${day.date}T00:00:00Z`));
    return `<div class="day"><strong>${day.count}</strong><meter min="0" max="${max}" value="${day.count}" aria-label="${weekday}"></meter><small>${weekday}</small></div>`;
  }).join('')}</div>`;
}

function home() {
  const resume = state.chapters.find(chapter => chapter.id === state.progress.continue_id);
  const first = resume || state.chapters[0];
  const due = state.progress.revision.filter(card => card.ready).length;
  return `<section class="hero" aria-labelledby="overview-title">
      <video class="landscape hero-art" data-scene="night" data-src="/assets/study-backdrop.webm" poster="/assets/study-backdrop-poster.avif" width="1280" height="716" preload="none" muted playsinline loop aria-hidden="true"></video>
      <video class="landscape hero-art" data-scene="day" data-src="/assets/study-backdrop-day.webm" poster="/assets/study-backdrop-day.avif" width="1280" height="716" preload="none" muted playsinline loop aria-hidden="true"></video>
      <div class="hero-content">
        <p class="hero-class">Class ${state.grade} · Physics, Chemistry &amp; Mathematics</p>
        <h1 id="overview-title">Make room <em>for curiosity.</em></h1>
        <p class="hero-description">Explore your chapters, build confidence with practice, and get help when you’re stuck.</p>
        ${link(resume ? 'Continue studying' : 'Explore the library', resume ? `#lesson/${resume.id}` : '#learn', 'glass hero-cta')}
      </div>
      <button class="backdrop-control" type="button" data-action="backdrop">${state.backdropPaused ? 'Play backdrop' : 'Pause backdrop'}</button>
    </section>
    <div class="overview-content">
      <section aria-labelledby="subjects-title"><div class="section-title"><h2 id="subjects-title">Your subjects</h2><a href="#learn">All chapters →</a></div>${subjectCards()}</section>
      <section class="section lower-grid"><article class="card next-card"><div class="eyebrow">Study next</div><h3>${esc(first?.title || 'Study library')}</h3><p>${esc(first ? `${first.subject} · Chapter ${first.number}` : `Class ${state.grade}`)}</p>${link('Open chapter →', first ? `#lesson/${first.id}` : '#learn', 'secondary')}</article><article class="card"><div class="section-title"><h2>This week</h2><a href="#progress">View progress →</a></div>${weeklyActivity()}</article></section>
      <section class="section"><a href="#revision" class="card inline-card">${subjectIcon('')}<div class="body"><h3>Revision</h3><p>${due ? `${plural(due, 'chapter')} ready to review` : 'Practise a chapter to start your revision queue.'}</p></div><span class="arrow" aria-hidden="true">→</span></a></section>
    </div>`;
}

function chapterRows(items) {
  if (!items.length) return '<p class="notice">No chapters match your search.</p>';
  return `<div class="library-list">${items.map(chapter => `<a href="#lesson/${chapter.id}" class="card inline-card library-item ${chapter.subject.toLowerCase()}"><span class="lesson-number">${String(chapter.number).padStart(2, '0')}</span><div class="body"><h3>${esc(chapter.title)}</h3><p>${esc(chapter.subject)} · ${chapter.page_count ? `${plural(chapter.page_count, 'textbook page')}` : 'Study note'}${state.progress.state[chapter.id]?.completed ? ' · Completed' : ''}</p></div><span class="arrow" aria-hidden="true">→</span></a>`).join('')}</div>`;
}

function filterChapters(query, subject) {
  const keywords = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return state.chapters.filter(chapter => (subject === 'All' || chapter.subject === subject) && keywords.every(word => `${chapter.title} ${chapter.subject}`.toLowerCase().includes(word)));
}

function libraryHref(subject, grade) {
  if (grade) return `#learn/${subject}/${grade}`;
  return subject === 'All' ? '#learn' : `#learn/${subject}`;
}

function library(subject, grade) {
  const subjectsForLibrary = ['All', ...subjects, 'Saved'];
  const filterLink = (label, href, active) => `<a class="tab" href="${href}"${active ? ' aria-current="page"' : ''}>${label}</a>`;
  return `${heading('Study library', 'Chapter notes, textbook pages and knowledge checks.')}
    <div class="library-tools">
      <nav class="tabs" aria-label="Filter by class">${[null, 11, 12].map(value => filterLink(value ? `Class ${value}` : 'Both classes', libraryHref(subject, value), grade === value)).join('')}</nav>
      <nav class="tabs" aria-label="Filter by subject or saved chapters">${subjectsForLibrary.map(value => filterLink(value === 'All' ? 'All subjects' : value, libraryHref(value, grade), subject === value)).join('')}</nav>
      <input id="library-query" type="search" placeholder="Search chapters" aria-label="Search chapters across the library">
    </div>
    <p id="library-status" class="sr-only" role="status"></p>
    <p id="shelf-keys" class="sr-only">Use the left and right arrow keys to browse a shelf. Press Enter to take a book off the shelf.</p>
    <div id="chapter-results"></div>`;
}

function libraryBook(chapter, progress, first) {
  const number = String(chapter.number).padStart(2, '0');
  const title = esc(chapter.title);
  const format = chapter.page_count ? plural(chapter.page_count, 'textbook page') : 'Study note';
  const status = progress.completed ? ' · Completed' : progress.saved ? ' · Saved' : '';
  return `<li class="shelf-book" data-chapter="${esc(chapter.id)}"${first ? ' data-open' : ''}>
    <button class="book-select" type="button" aria-haspopup="dialog" aria-expanded="${first}" tabindex="${first ? 0 : -1}" title="${title}" aria-label="Chapter ${esc(number)}. ${title}. ${format}${status}">
      <span class="book-spine" aria-hidden="true"><span class="book-number">${esc(number)}</span><span class="book-spine-title">${title}</span></span>
      <span class="book-cover" aria-hidden="true"><span class="book-number">Chapter ${esc(number)}</span><span class="book-cover-title">${title}</span><span class="book-format">${format}${status}</span></span>
    </button>
    <a class="book-read" href="#lesson/${segment(chapter.id)}" aria-label="Take out ${title}"${first ? '' : ' hidden'}>Take out book <span aria-hidden="true">↗</span></a>
  </li>`;
}

function libraryShelves(collections, scope, query) {
  const keywords = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  let count = 0;
  const classes = collections.map(({grade, chapters, progress}) => {
    const shelves = subjects.map(subject => {
      if (scope !== 'All' && scope !== 'Saved' && scope !== subject) return '';
      const filtered = chapters.filter(chapter => {
        const label = `${chapter.title} ${subject} class ${grade} chapter ${chapter.number}`.toLowerCase();
        return chapter.subject === subject && (scope !== 'Saved' || progress.state[chapter.id]?.saved) && keywords.every(word => label.includes(word));
      });
      if (!filtered.length) return '';
      count += filtered.length;
      const shelf = `shelf-${grade}-${subject.toLowerCase()}`;
      return `<section class="subject-shelf" data-subject="${subject.toLowerCase()}" aria-labelledby="${shelf}-title">
        <header class="shelf-heading">
          <div class="shelf-name"><h3 id="${shelf}-title">${subject}</h3><p>${plural(filtered.length, 'chapter')}</p></div>
          <div class="shelf-controls">
            <button type="button" data-shelf-scroll="-1" aria-label="Browse earlier Class ${grade} ${subject} chapters" aria-controls="${shelf}" disabled>←</button>
            <button type="button" data-shelf-scroll="1" aria-label="Browse later Class ${grade} ${subject} chapters" aria-controls="${shelf}" disabled>→</button>
          </div>
        </header>
        <div class="shelf-viewport" id="${shelf}" data-lenis-prevent-horizontal>
          <ul class="shelf-books" role="list" aria-label="Class ${grade} ${subject} chapters" aria-describedby="shelf-keys">${filtered.map((chapter, index) => libraryBook(chapter, progress.state[chapter.id] || {}, index === 0)).join('')}</ul>
        </div>
        <div class="shelf-ledge" aria-hidden="true"></div>
      </section>`;
    }).join('');
    return shelves ? `<section class="shelf-class" aria-labelledby="shelf-class-${grade}"><h2 id="shelf-class-${grade}">Class ${grade}</h2><div class="class-shelves">${shelves}</div></section>` : '';
  }).join('');
  const empty = scope === 'Saved' && !keywords.length ? 'Save a chapter while reading to add it to this shelf.' : 'No chapters match your search or filters.';
  return { html: classes || `<p class="notice section">${empty}</p>`, count };
}

function lesson(chapter) {
  const status = state.progress.state[chapter.id] || {};
  const pageButtons = chapter.pages.map(page => `<button type="button" data-action="page" data-id="${page.page_id}" data-label="${esc(page.printed_page ?? page.physical_pdf_page)}" aria-label="Open ${page.printed_page == null ? 'PDF page' : 'printed page'} ${esc(page.printed_page ?? page.physical_pdf_page)}">${esc(page.printed_page ?? page.physical_pdf_page)}</button>`).join('');
  return `${heading(chapter.title, '', `Class ${chapter.grade} · ${chapter.subject} · Chapter ${chapter.number}`)}
    <div class="read-layout"><article class="card"><h2>Study note</h2><p>${esc(chapter.study_note)}</p>
      <div class="actions"><button class="button secondary" type="button" data-action="complete" data-id="${chapter.id}" data-value="${!status.completed}">${status.completed ? '✓ Completed' : 'Mark complete'}</button><button class="button secondary" type="button" data-action="save" data-id="${chapter.id}" data-value="${!status.saved}">${status.saved ? '★ Saved' : '☆ Save'}</button></div></article>
      <article class="card"><h2>Textbook pages</h2>
        <p class="muted">${chapter.pages.length ? 'Read the volume or open a verified page from this chapter.' : 'Individual pages have not been mapped for this chapter.'}</p>
        <button class="button secondary" type="button" data-action="read-book" data-id="${chapter.id}" data-book-title="${esc(chapter.title)}">Open textbook</button>
        <div class="page-list" data-lenis-prevent>${pageButtons}</div>
      </article></div>
    <article class="card section inline-card"><div class="body"><h2>Check your understanding</h2><p>Try the chapter question, then review the explanation.</p></div>${link('Start practice →', `#practice/${chapter.subject}/${chapter.id}`)}</article>
    <div class="section actions">${link('← Study library', `#learn/${chapter.subject}`, 'secondary')}${link('Ask about this chapter', `#tutor/${chapter.subject}/${chapter.id}`, 'ghost')}</div>`;
}

function subjectSelect(selected) {
  return `<select name="subject" id="scope-subject">${subjects.map(subject => `<option${subject === selected ? ' selected' : ''}>${subject}</option>`).join('')}</select>`;
}

function chapterOptions(subject, selected) {
  return `<option value="">Mixed chapters</option>${state.chapters.filter(chapter => chapter.subject === subject).map(chapter => `<option value="${chapter.id}"${chapter.id === selected ? ' selected' : ''}>${esc(chapter.title)}</option>`).join('')}`;
}

function practice(subject, chapter) {
  if (subjects.includes(subject)) state.scope = subject;
  return `${heading('Practice', 'Get instant feedback and build a revision queue.')}<form class="card practice-form" id="practice-form"><h2>Build a practice session</h2><div class="field-grid"><label class="field">Subject${subjectSelect(state.scope)}</label><label class="field">Chapter<select name="chapter" id="practice-chapter">${chapterOptions(state.scope, chapter)}</select></label><label class="field">Question source<select id="practice-mode" name="mode"><option value="curriculum">SmartEd question bank</option>${state.features.ai ? '<option value="ai">AI textbook practice</option>' : ''}</select></label><label class="field" id="count-field">Questions<select name="count"><option value="5">5</option><option value="3">3</option><option value="10">10</option></select></label><label class="field" id="difficulty-field" hidden>Difficulty<select name="difficulty"><option value="medium">Medium</option><option value="easy">Easy</option><option value="hard">Hard</option></select></label></div><p class="muted" id="practice-help"></p><div class="actions"><button class="button" type="submit">Start practice →</button></div><div id="form-error"></div></form>`;
}

function syncPractice() {
  const form = document.querySelector('#practice-form');
  if (!form) return;
  const single = form.elements.mode.value === 'curriculum' && Boolean(form.elements.chapter.value);
  document.querySelector('#count-field').hidden = single;
  document.querySelector('#difficulty-field').hidden = form.elements.mode.value !== 'ai';
  document.querySelector('#practice-help').textContent = single ? 'One chapter knowledge check.' : form.elements.mode.value === 'ai' ? 'Questions are generated from available textbook evidence.' : 'Mixed practice draws from the selected subject and prioritises chapters due for revision.';
}

function quiz(session) {
  const feedback = session.feedback;
  const evaluated = new Map((feedback?.evaluations || []).map(item => [item.question_id, item]));
  return `${heading(feedback ? 'Practice results' : `${session.quiz.subject} practice`, feedback ? `${feedback.score} out of ${feedback.maximum_score} points` : `${plural(session.quiz.questions.length, 'question')} · Class ${session.quiz.class}`)}<form id="quiz-form" class="wide stack" data-id="${esc(session.session_id)}">${session.quiz.questions.map((item, index) => {
    const evaluation = evaluated.get(item.question_id);
    const expected = item.options.find(option => option.id === evaluation?.expected_answer)?.text || evaluation?.expected_answer;
    return `<article class="card quiz-item"><div class="eyebrow">${esc(item.topic)}</div><h3 id="question-${index}">${index + 1}. ${esc(item.question)}</h3>${feedback ? `<div class="feedback ${evaluation?.is_correct ? 'correct' : ''}"><strong>${evaluation?.is_correct ? 'Correct' : evaluation?.status === 'invalid_submission' ? 'Unanswered' : 'Review this question'}</strong><p>${esc(expected)}</p><p>${esc(evaluation?.explanation)}</p></div>` : item.question_type === 'mcq' ? `<div role="radiogroup" aria-labelledby="question-${index}" class="options">${item.options.map(option => `<label class="option"><input type="radio" name="${esc(item.question_id)}" value="${esc(option.id)}"><span>${esc(option.text)}</span></label>`).join('')}</div>` : `<input name="${esc(item.question_id)}" aria-labelledby="question-${index}" maxlength="3000">`}</article>`;
  }).join('')}<div class="actions">${feedback ? `${link('Practise again', '#practice')}${link('Review mistakes', '#revision', 'secondary')}` : '<button class="button" type="submit">Submit answers</button>'}</div><div id="form-error"></div></form>`;
}

function tutor(subject, chapter) {
  if (subjects.includes(subject)) state.scope = subject;
  const title = state.chapters.find(item => item.id === chapter)?.title;
  const passage = readerPassage?.chapter === chapter ? readerPassage : null;
  readerPassage = undefined;
  const question = passage ? `Explain this passage from ${passage.title}, ${passage.pageLabel}:\n\n“${passage.quote}”` : title ? `Explain ${title}.` : '';
  return `${heading('Ask tutor', 'Ask a doubt and open the textbook pages behind the response.')}<div class="wide stack"><form id="tutor-form" class="card"><div class="field-grid"><label class="field">Subject${subjectSelect(state.scope)}</label></div><div id="prompts" class="prompt-row">${promptButtons()}</div><label class="field">Your question<textarea name="question" maxlength="1200" placeholder="Type a concept, formula or question…">${esc(question)}</textarea></label>${state.features.vision ? '<p class="section"><label>Attach a question image <input type="file" name="image" accept="image/jpeg,image/png,image/webp"></label></p>' : ''}<div class="section actions"><button class="button" type="submit">${state.features.ai ? 'Ask tutor ✦' : 'Find study help →'}</button></div><div id="form-error"></div></form><div id="tutor-result" aria-live="polite"></div></div>`;
}

function promptButtons() {
  return prompts[state.grade][state.scope].map(prompt => `<button type="button" class="tab" data-action="prompt" data-value="${esc(prompt)}">${esc(prompt)}</button>`).join('');
}

function tutorResult(result) {
  const notes = result.study_notes || [];
  const citations = new Set((result.citations || []).map(citation => citation.page_id));
  const evidence = (result.evidence || []).filter(item => result.status !== 'ok' || citations.has(item.page_id));
  if (!notes.length && !evidence.length && !result.answer) return errorBox(result.error || result.abstention_reason || 'Try a more specific textbook question.');
  const sources = evidence.map(item => {
    const note = item.source_kind === 'study_note';
    const label = note ? 'Study note' : `${item.printed_page == null ? 'PDF p.' : 'p.'} ${esc(item.printed_page ?? item.physical_pdf_page)}`;
    const action = note ? `<a href="#lesson/${esc(item.chapter_id)}">Open study note</a>`
      : `<button type="button" class="button secondary" data-action="page" data-id="${esc(item.page_id)}" data-label="${esc(item.printed_page ?? item.physical_pdf_page)}">Open original page</button>`;
    return `<details class="source-card"><summary>${esc(item.chapter_title || item.subject)} · ${label}</summary><p>${esc(item.excerpt)}</p>${action}</details>`;
  });
  return `<section class="card tutor-result"><h2>${result.status === 'ok' ? 'Tutor answer' : 'Study references'}</h2>${result.error ? errorBox(result.error) : ''}${result.answer ? `<p>${esc(result.answer)}</p>` : ''}${result.explanation ? `<h3>Explanation</h3><p>${esc(result.explanation)}</p>` : ''}${notes.length ? `<h3>Chapter notes</h3><div class="stack">${notes.map(note => `<div class="source-card"><a href="#lesson/${note.id}"><strong>${esc(note.title)} →</strong></a><p>${esc(note.study_note)}</p></div>`).join('')}</div>` : ''}${sources.length ? `<h3>Evidence</h3><div class="stack">${sources.join('')}</div>` : ''}</section>`;
}

function progress() {
  return `<div class="progress-heading">${heading('Your progress', `Class ${state.grade} study activity and practice estimates.`)}<button class="button secondary" type="button" data-action="profile">Student profile</button></div><div class="stats">${[['Chapters completed', state.progress.completed], ['Quizzes submitted', state.progress.quiz_count], ['Quiz items', state.progress.answered]].map(([label, value]) => `<article class="card"><h3>${label}</h3><div class="metric">${value}</div></article>`).join('')}</div><section class="section lower-grid"><article class="card"><h2>Activity this week</h2>${weeklyActivity()}</article><article class="card stack"><h2>Subject practice</h2>${state.progress.subjects.map(item => `<div class="inline-card ${item.subject.toLowerCase()}">${subjectIcon(item.subject)}<div class="body"><h3>${item.subject}</h3><p>${item.attempted ? `${item.correct} / ${item.attempted} distinct checks correct` : 'No graded curriculum checks yet'}</p></div><strong>${item.estimate == null ? '—' : `${item.estimate}%`}</strong></div>`).join('')}<p class="muted">Estimates appear after three distinct question-bank answers in a subject.</p></article></section><section class="section"><div class="section-title"><h2>Recent practice</h2></div><div class="stack">${state.progress.recent.length ? state.progress.recent.map(item => `<a class="card inline-card" href="#quiz/${segment(item.session_id)}"><div class="body"><h3>${esc(item.subject)} practice</h3><p>${formatDate(item.date)}</p></div><strong>${item.score} / ${item.maximum_score} →</strong></a>`).join('') : '<p class="notice">Your submitted quizzes will appear here.</p>'}</div></section>`;
}

function revision(selected) {
  const rows = state.progress.revision;
  const current = rows.find(item => item.id === selected);
  if (current) return `${heading(current.title, '', 'Revision')}<article id="flashcard" class="wide card review-card" data-id="${current.id}"><h2>Recall the chapter’s key idea</h2><p>Try explaining it aloud or in your notes before checking the study note.</p><div class="actions"><button type="button" class="button" data-action="reveal" data-id="${current.id}">Reveal study note</button></div></article><div class="section">${link('← Revision queue', '#revision', 'secondary')}</div>`;
  return `${heading('Revision queue', 'Revisit missed questions and schedule your next review.')}<div class="section-title"><h2>Due to review</h2></div><div class="stack">${reviewRows(rows.filter(row => row.ready), 'You’re caught up. Missed knowledge checks will appear here.')}</div><div class="section"><div class="section-title"><h2>Scheduled</h2></div><div class="stack">${reviewRows(rows.filter(row => !row.ready), 'Reviewed chapters will appear here with their next review date.')}</div></div>`;
}

function reviewRows(rows, empty) {
  return rows.length ? rows.map(item => `<a class="card inline-card ${item.subject.toLowerCase()}" href="#revision/${item.id}">${subjectIcon(item.subject)}<div class="body"><h3>${esc(item.title)}</h3><p>${item.subject} · ${formatDate(item.due)}</p></div><span class="arrow" aria-hidden="true">→</span></a>`).join('') : `<p class="notice">${esc(empty)}</p>`;
}

async function loadGrade(grade) {
  const [chapters, progress] = await Promise.all([api(`/chapters?grade=${grade}`), api(`/dashboard?grade=${grade}`)]);
  return {grade, chapters, progress};
}

async function refresh() {
  const {grade, chapters, progress} = await loadGrade(state.grade);
  if (grade === state.grade) { state.chapters = chapters; state.progress = progress; }
}

async function render() {
  if (!state.profile) return;
  const epoch = ++state.epoch;
  const [page, detail, extra] = route();
  const librarySubject = [...subjects, 'Saved'].includes(detail) ? detail : 'All';
  const libraryGrade = ['11', '12'].includes(extra) ? Number(extra) : null;
  const hash = location.hash || '#home';
  const changed = hash !== renderedHash;
  if (changed) stopScrollMomentum();
  document.title = `SmartEd · ${titles[page]}`;
  document.querySelectorAll('[data-nav]').forEach(anchor => {
    if (titles[anchor.dataset.nav] === titles[page]) anchor.setAttribute('aria-current', 'page');
    else anchor.removeAttribute('aria-current');
  });
  main.setAttribute('aria-busy', 'true');
  main.inert = changed && renderedHash !== undefined;
  try {
    const otherGrade = state.grade === 11 ? 12 : 11;
    const [, additionalGrade] = await Promise.all([refresh(),
      page === 'learn' && libraryGrade !== state.grade ? loadGrade(otherGrade) : null]);
    if (epoch !== state.epoch) return;
    let html;
    switch (page) {
      case 'learn': html = library(librarySubject, libraryGrade); break;
      case 'lesson': {
        const chapter = await api(`/chapters/${segment(detail)}`);
        if (epoch !== state.epoch) return;
        if (chapter.grade !== state.grade) { await setGrade(chapter.grade); return; }
        await api(`/chapters/${chapter.id}/activity`, { method: 'PUT', body: {} });
        html = lesson(chapter); break;
      }
      case 'practice': html = practice(detail, extra); break;
      case 'quiz': html = quiz(await api(`/practice/${segment(detail)}`)); break;
      case 'tutor': html = tutor(detail, extra); break;
      case 'progress': html = progress(); break;
      case 'revision': html = revision(detail); break;
      default: html = home();
    }
    if (epoch !== state.epoch) return;
    pauseBackdrops();
    backdropObserver.disconnect();
    backdropVisible = false;
    backdropVideo = undefined;
    disposeLibrary?.();
    disposeLibrary = undefined;
    document.body.dataset.view = page;
    main.innerHTML = html;
    if (page === 'learn') {
      const catalog = [{grade: state.grade, chapters: state.chapters, progress: state.progress}, additionalGrade]
        .filter(collection => collection && (!libraryGrade || collection.grade === libraryGrade))
        .sort((left, right) => left.grade - right.grade);
      disposeLibrary = bindBookshelves(main, query => libraryShelves(catalog, librarySubject, query), (chapter, source) => reader.show(chapter, source));
    }
    const hero = main.querySelector('.hero');
    if (hero) backdropObserver.observe(hero);
    renderedHash = hash;
    syncPractice();
    if (changed) {
      main.inert = false;
      restorePageScroll();
      main.focus({preventScroll: true});
      if (page === 'home') main.querySelector('.hero').classList.add('hero-entering');
      else animateView(main);
    }
  } catch (error) {
    if (epoch === state.epoch) {
      disposeLibrary?.();
      disposeLibrary = undefined;
      main.innerHTML = errorBox(error.message);
    }
  } finally {
    if (epoch === state.epoch) {
      main.inert = false;
      main.setAttribute('aria-busy', 'false');
    }
  }
}

function openDialog(title, content) {
  dialogContent.innerHTML = `<div class="dialog-header"><h2 id="dialog-title">${esc(title)}</h2><button type="button" class="button secondary" data-action="close" aria-label="Close dialog">×</button></div>${content}`;
  if (!dialog.open) {
    stopScrollMomentum();
    dialog.showModal();
  }
}

function search() {
  openDialog('Find a chapter', `<label class="field">Search Class ${state.grade}<input id="dialog-query" type="search" placeholder="Chapter or subject"></label><div class="section" id="dialog-results">${chapterRows(state.chapters.slice(0, 6))}</div>`);
  dialog.querySelector('input').focus({preventScroll: true});
}

function updateProfileUI() {
  document.querySelector('#current-grade').textContent = `Class ${state.grade}`;
  gradeOptions.forEach(option => option.setAttribute('aria-pressed', String(Number(option.dataset.value) === state.grade)));
  const account = document.querySelector('#account-link');
  account.textContent = state.authenticated ? 'Account' : 'Sign in';
  if (state.authenticated) account.dataset.action = 'profile';
  document.querySelector('.menu-account').hidden = state.authenticated;
  document.querySelector('#mode-label').textContent = state.features.ai ? 'AI tutor connected' : (state.features.textbook_assets_available ? 'Local study mode' : 'Offline demo mode');
}

async function setGrade(grade, name = state.profile.name) {
  state.profile = await api('/profile', {method:'PUT', body:{name, grade}});
  state.grade = state.profile.grade;
  updateProfileUI();
  await render();
}

document.addEventListener('click', async (event) => {
  const target = event.target.closest('[data-action]');
  if (!gradeControl.contains(event.target)) closeGradeControl();
  if (topbar.hasAttribute('data-menu-open')) {
    const navLink = event.target.closest('[data-nav], .brand');
    if (navLink || gradeControl.contains(event.target) || !event.target.closest('.topbar')) {
      setMenu(false, navLink?.hash === (location.hash || '#home'));
    }
  }
  if (!target) { if (dialog.open && event.target.closest('a[href^="#"]')) dialog.close(); return; }
  const {action, id, value, label} = target.dataset;
  try {
    switch (action) {
      case 'menu': setMenu(!topbar.hasAttribute('data-menu-open')); break;
      case 'grade': {
        const grade = Number(value);
        closeGradeControl(true);
        if (!state.profile || grade === state.grade || gradeControl.hasAttribute('aria-busy')) return;
        gradeControl.setAttribute('aria-busy', 'true');
        gradeOptions.forEach(option => { option.disabled = true; });
        try {
          const [page, subject] = route();
          if (['lesson', 'quiz'].includes(page)) history.replaceState(null, '', libraryHref('All', grade));
          if (page === 'learn') history.replaceState(null, '', libraryHref([...subjects, 'Saved'].includes(subject) ? subject : 'All', grade));
          await setGrade(grade);
        } finally {
          gradeControl.removeAttribute('aria-busy');
          gradeOptions.forEach(option => { option.disabled = false; });
        }
        break;
      }
      case 'search':
        if (!state.progress) return;
        if (topbar.hasAttribute('data-menu-open')) setMenu(false, true);
        search(); break;
      case 'profile':
        if (!state.profile) return;
        event.preventDefault();
        if (topbar.hasAttribute('data-menu-open')) setMenu(false, true);
        openDialog('Student profile', `<form id="profile-form" class="stack"><label class="field">Display name<input name="name" value="${esc(state.profile.name)}" maxlength="60" placeholder="Your name"></label><p class="muted">Progress is stored for this browser on this SmartEd server.</p><div class="actions"><button class="button" type="submit">Save profile</button>${link('Account', '/auth', 'secondary')}</div><div id="form-error"></div></form>`);
        break;
      case 'backdrop':
        state.backdropPaused = !state.backdropPaused;
        target.textContent = state.backdropPaused ? 'Play backdrop' : 'Pause backdrop';
        syncBackdrop();
        break;
      case 'close': dialog.close(); break;
      case 'read-book': reader.show(id, target); break;
      case 'prompt': document.querySelector('#tutor-form textarea').value = value; document.querySelector('#tutor-form textarea').focus(); break;
      case 'page': {
        openDialog(`Textbook page ${label}`, '<p id="page-result" class="loading">Loading the original page…</p>');
        const result = document.querySelector('#page-result');
        const image = new Image(); image.className = 'page-image'; image.alt = `Textbook page ${label}`;
        image.onload = () => result.replaceWith(image);
        image.onerror = () => { result.textContent = 'This original page is unavailable on this device.'; };
        image.src = `/api/pages/${segment(id)}`;
        break;
      }
      case 'save':
      case 'complete': {
        target.disabled = true;
        await api(`/chapters/${segment(id)}/activity`, {method:'PUT', body:{[action === 'save' ? 'saved' : 'completed']: value === 'true'}});
        await render();
        break;
      }
      case 'reveal': {
        target.disabled = true;
        const chapter = await api(`/chapters/${segment(id)}`);
        document.querySelector('#flashcard').innerHTML = `<h2>Study note</h2><p>${esc(chapter.study_note)}</p><div class="actions"><button class="button secondary" type="button" data-action="rate" data-id="${id}" data-value="false">Review again</button><button class="button" type="button" data-action="rate" data-id="${id}" data-value="true">I recalled it</button></div>`;
        break;
      }
      case 'rate': {
        target.closest('.actions').querySelectorAll('button').forEach(button => { button.disabled = true; });
        const result = await api(`/revision/${segment(id)}`, {method:'POST', body:{recalled:value === 'true'}});
        toast(`Next review ${formatDate(result.due)}`); navigate('revision'); break;
      }
    }
  } catch (error) { target.disabled = false; toast(error.message); }
});

document.addEventListener('input', (event) => {
  const input = event.target;
  if (input.id === 'dialog-query') document.querySelector('#dialog-results').innerHTML = chapterRows(filterChapters(input.value, 'All').slice(0, 12));
});

document.addEventListener('change', async (event) => {
  const input = event.target;
  if (input.id === 'scope-subject') {
    state.scope = input.value;
    const chapter = document.querySelector('#practice-chapter');
    if (chapter) { chapter.innerHTML = chapterOptions(state.scope); syncPractice(); }
    const suggestions = document.querySelector('#prompts');
    if (suggestions) suggestions.innerHTML = promptButtons();
  }
  if (['practice-chapter', 'practice-mode'].includes(input.id)) syncPractice();
});

document.addEventListener('submit', async (event) => {
  const form = event.target;
  if (!['tutor-form','practice-form','quiz-form','profile-form'].includes(form.id)) return;
  event.preventDefault();
  const data = new FormData(form);
  const button = event.submitter || form.querySelector('[type="submit"]');
  const errors = form.querySelector('#form-error');
  button.disabled = true;
  errors.innerHTML = '';
  try {
    if (form.id === 'profile-form') { await setGrade(state.grade, data.get('name')); dialog.close(); toast('Profile saved'); }
    if (form.id === 'practice-form') {
      const response = await api('/practice', {method:'POST', body:{grade:state.grade, subject:data.get('subject'), chapter_id:data.get('chapter') || null, mode:data.get('mode'), count:Number(data.get('count')), difficulty:data.get('difficulty')}});
      if (response.status !== 'ok') throw new Error(response.message || 'Practice is unavailable for this selection.');
      navigate(`quiz/${response.session_id}`);
    }
    if (form.id === 'quiz-form') { await api(`/practice/${segment(form.dataset.id)}/submit`, {method:'POST', body:{answers:Object.fromEntries(data)}}); await render(); }
    if (form.id === 'tutor-form') {
      const target = document.querySelector('#tutor-result');
      const image = data.get('image');
      data.set('grade', state.grade);
      target.innerHTML = '<p class="loading" role="status">Finding study evidence…</p>';
      try {
        const response = image?.size ? await api('/tutor/image', {method:'POST', body:data}) : await api('/tutor', {method:'POST', body:{grade:state.grade, subject:data.get('subject'), question:data.get('question')}});
        target.innerHTML = tutorResult(response);
      } catch (error) { target.innerHTML = errorBox(error.message); }
    }
  } catch (error) { errors.innerHTML = errorBox(error.message); }
  finally { button.disabled = false; }
});

gradeControl.addEventListener('focusout', event => {
  if (event.relatedTarget && !gradeControl.contains(event.relatedTarget)) closeGradeControl();
});
window.addEventListener('hashchange', () => { reader.dismiss(); closeGradeControl(); setMenu(false); render(); });
matchMedia('(min-width: 1051px)').addEventListener('change', () => setMenu(false));
reduceMotion.addEventListener('change', syncBackdrop);
document.addEventListener('visibilitychange', syncBackdrop);
new MutationObserver(syncBackdrop).observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']});
document.querySelector('.skip').addEventListener('click', event => {
  event.preventDefault();
  restorePageScroll();
  main.focus({preventScroll: true});
});
startScrolling();
document.addEventListener('keydown', (event) => {
  if (reader.open) return;
  if (event.key === 'Escape' && dialog.open && !event.isComposing) {
    event.preventDefault();
    dialog.close();
    return;
  }
  if (event.key === 'Escape' && gradeControl.open && !event.isComposing) {
    event.preventDefault();
    closeGradeControl(true);
    return;
  }
  if (event.key === 'Escape' && topbar.hasAttribute('data-menu-open') && !event.isComposing) {
    event.preventDefault();
    setMenu(false, true);
  }
  if (event.key === '/' && state.progress && !dialog.open && !event.target.matches('textarea,input,select,[contenteditable]')) {
    event.preventDefault();
    closeGradeControl();
    if (topbar.hasAttribute('data-menu-open')) setMenu(false, true);
    search();
  }
});

try {
  const session = await api('/session');
  state.profile = session.profile; state.features = session.features; state.grade = session.profile.grade;
  state.authenticated = session.auth?.authenticated === true;
  updateProfileUI(); await render();
} catch (error) { main.innerHTML = errorBox(error.message); main.setAttribute('aria-busy', 'false'); }
