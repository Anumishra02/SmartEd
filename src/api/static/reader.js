import {computeFold} from './reader-fold.js';
import {ReaderMedia} from './reader-media.js';
import {restorePageScroll, stopScrollMomentum} from './scrolling.js?v=2';

const reduce = matchMedia('(prefers-reduced-motion: reduce)');
const narrow = matchMedia('(max-width: 760px)');
const esc = value => String(value ?? '').replace(/[&<>"']/g, character => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[character]));
const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
const storageKey = book => `smarted-reader-v1:${book}`;

function spread(page, total, single) {
  if (single || page === 1) return [null, page];
  const left = page % 2 === 0 ? page : page - 1;
  return [left, left < total ? left + 1 : null];
}

const roomMarkup = `
  <div class="reader-shell">
    <header class="reader-head">
      <button class="reader-button" type="button" data-reader="return">← Back</button>
      <div class="reader-heading"><h1 id="reader-title"></h1><p id="reader-location" aria-live="polite"></p></div>
      <div class="reader-actions reader-reading">
        <button class="reader-button" type="button" data-reader="contents" aria-expanded="false">Contents</button>
        <button class="reader-button" type="button" data-reader="bookmarks" aria-expanded="false">Bookmarks</button>
        <button class="reader-button" type="button" data-reader="select" aria-label="Select text" aria-pressed="false"><span class="reader-label-full">Select text</span><span class="reader-label-short" aria-hidden="true">Text</span></button>
        <button class="reader-button" type="button" data-reader="ask" hidden>Ask AI Tutor</button>
        <button class="reader-button" type="button" data-reader="expanded" aria-pressed="false">Expand</button>
        <button class="reader-button" type="button" data-reader="close-cover" aria-label="Close book"><span class="reader-label-full">Close book</span><span class="reader-label-short" aria-hidden="true">Close</span></button>
      </div>
    </header>
    <div class="reader-desk" data-lenis-prevent>
      <div class="reader-mat">
        <div class="reader-book">
          <button class="reader-closed" type="button" data-reader="open" disabled></button>
          <div class="reader-pages" hidden>
            <div class="reader-paper-stack left" aria-hidden="true"></div><div class="reader-paper-stack right" aria-hidden="true"></div>
            <div class="reader-page left"><div class="reader-sheet"></div></div>
            <div class="reader-page right"><div class="reader-sheet"></div></div>
            <span class="reader-corner left top" aria-hidden="true"></span><span class="reader-corner left bottom" aria-hidden="true"></span>
            <span class="reader-corner right top" aria-hidden="true"></span><span class="reader-corner right bottom" aria-hidden="true"></span>
            <button class="reader-corner-turn left" type="button" data-reader="previous-corner" data-turn-direction="-1" aria-label="Previous spread">
              <span class="reader-corner-caption" aria-hidden="true"><span class="reader-corner-arrow">‹</span><span class="reader-corner-previous">Previous</span></span>
            </button>
            <button class="reader-corner-turn right" type="button" data-reader="next-corner" data-turn-direction="1" aria-label="Next spread">
              <span class="reader-corner-caption" aria-hidden="true"><span class="reader-corner-mouse">Click or drag</span><span class="reader-corner-touch">Tap or swipe</span><span class="reader-corner-arrow">›</span></span>
            </button>
            <button class="reader-ribbon" type="button" data-reader="mark" aria-label="Bookmark current page" aria-pressed="false">◆</button>
            <div class="reader-turn" aria-hidden="true" hidden>
              <div class="reader-cast"></div>
              <div class="reader-leaf reader-turn-front"><div class="reader-sheet"></div><div class="reader-crease"></div></div>
              <div class="reader-leaf reader-turn-back"><div class="reader-sheet"></div><div class="reader-shine"></div></div>
            </div>
          </div>
        </div>
      </div>
    </div>
    <div class="reader-entry"><p role="status" hidden></p><button class="reader-button" type="button" data-reader="chapter-start" hidden></button><button class="reader-button" type="button" data-reader="notes">Study notes</button></div>
    <aside class="reader-panel" aria-labelledby="reader-panel-title" data-lenis-prevent hidden></aside>
    <footer class="reader-foot reader-reading">
      <nav class="reader-nav" aria-label="Turn textbook pages">
        <button class="reader-button" type="button" data-reader="first" aria-label="First page">⇤</button>
        <button class="reader-button" type="button" data-reader="previous" aria-label="Previous spread">←</button>
        <button class="reader-button" type="button" data-reader="next" aria-label="Next spread">→</button>
        <button class="reader-button" type="button" data-reader="last" aria-label="Last page">⇥</button>
      </nav>
      <form class="reader-jump" aria-label="Go to PDF page" novalidate><label class="sr-only" for="reader-page-number">PDF page number</label><input id="reader-page-number" name="page" type="number" step="1" min="1" required><span class="reader-total"></span><button class="reader-button" type="submit">Go</button></form>
      <div class="reader-slider"><label class="sr-only" for="reader-progress">Reading position</label><input id="reader-progress" type="range" min="1" value="1"><div class="reader-marks" aria-hidden="true"></div></div>
      <div class="reader-zoom"><button class="reader-button" type="button" data-reader="zoom-out" aria-label="Zoom out">−</button><button class="reader-button" type="button" data-reader="zoom-reset" aria-label="Reset zoom">100%</button><button class="reader-button" type="button" data-reader="zoom-in" aria-label="Zoom in">+</button></div>
      <p class="reader-message" role="status" hidden></p>
    </footer>
  </div>`;

export function createBookReader(options) {
  let active;
  return {
    get open() { return Boolean(active); },
    show(chapter, origin, page) {
      if (active) return;
      stopScrollMomentum();
      active = new BookReader(options, chapter, origin, page, () => { active = undefined; });
      active.mount();
    },
    dismiss() { active?.returnToShelf(false, false); },
  };
}

class BookReader {
  constructor(options, chapter, origin, page, onClose) {
    this.options = options;
    this.chapter = chapter;
    this.origin = origin;
    this.sourceBook = origin?.closest('.shelf-book');
    this.shelf = origin?.closest('.shelf-viewport');
    this.shelfScroll = this.shelf?.scrollLeft;
    this.scroll = [window.scrollX, window.scrollY];
    this.onClose = onClose;
    this.deepPage = page;
    this.events = new AbortController();
    this.dialog = document.createElement('dialog');
    this.dialog.className = 'reader-room';
    this.dialog.setAttribute('aria-labelledby', 'reader-title');
    this.dialog.setAttribute('data-lenis-prevent', '');
    this.dialog.innerHTML = roomMarkup;
    this.book = this.find('.reader-book');
    this.desk = this.find('.reader-desk');
    this.coverButton = this.find('.reader-closed');
    this.turnLayer = this.find('.reader-turn');
    this.turnFront = this.find('.reader-turn-front');
    this.turnBack = this.find('.reader-turn-back');
    this.turnCrease = this.find('.reader-crease');
    this.turnCast = this.find('.reader-cast');
    this.turnShine = this.find('.reader-shine');
    this.panel = this.find('.reader-panel');
    this.pageInput = this.find('#reader-page-number');
    this.slider = this.find('#reader-progress');
    this.phase = 'front';
    this.page = 1;
    this.zoom = 1;
    this.marks = new Map();
    this.pendingMarks = new Set();
    this.positionQueue = Promise.resolve();
    this.handlePinchMove = event => this.pinchMove(event);
  }

  find(selector) { return this.dialog.querySelector(selector); }
  control(name) { return this.find(`[data-reader="${name}"]`); }
  get account() { return this.options.authenticated(); }
  get single() { return narrow.matches; }
  get dpi() { return this.zoom > 1.65 ? '240' : this.zoom > 1.05 ? '170' : '110'; }

  mount() {
    const signal = this.events.signal;
    const shelfCover = this.sourceBook?.querySelector('.book-cover');
    const rect = (this.sourceBook || this.origin)?.getBoundingClientRect();
    const title = shelfCover?.querySelector('.book-cover-title')?.textContent || this.origin?.dataset.bookTitle || 'Textbook';
    const dye = shelfCover && getComputedStyle(shelfCover).getPropertyValue('--cover-color');
    if (dye) this.book.style.setProperty('--cover-dye', dye.trim());
    this.find('#reader-title').textContent = title;
    this.temporaryTitle = title;
    this.setLayout(false);
    this.paintCover();
    this.entryMessage('Opening the registered textbook…');
    document.body.append(this.dialog);
    this.dialog.showModal();
    this.sourceBook?.classList.add('shelf-origin');
    this.control('return').focus({preventScroll: true});
    this.extraction = this.fly(rect, false);
    this.dialog.addEventListener('click', event => this.click(event), {signal});
    this.dialog.addEventListener('pointerdown', event => {
      if (event.target.closest('[data-reader="ask"]')) event.preventDefault();
    }, {signal});
    this.dialog.addEventListener('submit', event => this.submit(event), {signal});
    this.dialog.addEventListener('keydown', event => this.key(event), {signal});
    this.dialog.addEventListener('cancel', event => { event.preventDefault(); this.escape(); }, {signal});
    this.slider.addEventListener('input', () => { this.slider.setAttribute('aria-valuetext', this.pageLabel(Number(this.slider.value))); }, {signal});
    this.slider.addEventListener('change', () => this.jump(Number(this.slider.value)), {signal});
    narrow.addEventListener('change', () => { this.cancelTurn(); if (this.phase === 'reading') this.showSpread(); }, {signal});
    window.addEventListener('resize', () => { if (this.turn) this.cancelTurn(); }, {signal});
    window.addEventListener('pagehide', () => this.flushPosition(), {signal});
    document.addEventListener('selectionchange', () => this.updateSelection(), {signal});
    this.desk.addEventListener('pointerdown', event => this.pointerDown(event), {signal});
    this.desk.addEventListener('pointermove', event => this.pointerMove(event), {signal});
    this.desk.addEventListener('pointerup', event => this.pointerEnd(event), {signal});
    this.desk.addEventListener('pointercancel', event => this.pointerEnd(event, true), {signal});
    this.desk.addEventListener('touchstart', event => this.pinchStart(event), {signal, passive: true});
    this.desk.addEventListener('touchend', () => this.pinchEnd(), {signal});
    this.desk.addEventListener('touchcancel', () => this.pinchEnd(), {signal});
    this.load();
  }

  async load() {
    try {
      this.volume = await this.options.api(`/reader/chapters/${encodeURIComponent(this.chapter)}`);
      if (!this.dialog.open || this.closing) return;
      this.total = this.volume.page_count;
      this.media = new ReaderMedia(this.volume.id);
      this.pageInput.max = this.slider.max = this.total;
      this.find('.reader-total').textContent = `of ${this.total}`;
      const reading = this.account ? this.volume.reading : this.localReading();
      this.marks = new Map((Array.isArray(reading.bookmarks) ? reading.bookmarks : [])
        .filter(mark => this.validPage(mark?.page) && typeof mark.note === 'string').map(mark => [mark.page, mark.note]));
      this.chapterStart = this.volume.chapter_start;
      const resume = this.validPage(reading.page) ? reading.page : null;
      this.page = this.validPage(this.deepPage) ? this.deepPage : resume || this.chapterStart || 1;
      this.find('#reader-title').textContent = this.volume.title;
      this.paintCover(resume === this.page && !this.deepPage ? `Continue from ${this.pageLabel(this.page)}` : 'Open cover');
      this.coverButton.disabled = false;
      const start = this.control('chapter-start');
      if (this.chapterStart && this.chapterStart !== this.page) {
        start.textContent = `Start chapter · ${this.pageLabel(this.chapterStart)}`;
        start.hidden = false;
      }
      this.entryMessage(this.chapterStart || this.deepPage ? '' : 'This volume has no verified starting page for the selected chapter.');
      this.media.texture(this.page, this.dpi).catch(() => {});
    } catch (error) {
      if (this.dialog.open && !this.closing) this.entryMessage(error.message);
    }
  }

  localReading() {
    try { return JSON.parse(localStorage.getItem(storageKey(this.volume.id))) || {}; }
    catch { return {}; }
  }

  validPage(page) { return Number.isInteger(page) && page >= 1 && page <= this.total; }

  paintCover(action = '') {
    const title = this.volume?.title || this.temporaryTitle;
    this.coverButton.innerHTML = this.coverMarkup(title, this.phase === 'back', action);
  }

  coverMarkup(title, back, action = '') {
    const chapter = this.volume?.contents.find(item => item.id === this.chapter)?.title;
    return `<span class="reader-cover-eyebrow">${back ? 'Back cover' : 'SmartEd · Textbook library'}</span><span class="reader-cover-title">${esc(title)}</span>` +
      (chapter && !back ? `<span class="reader-cover-chapter">${esc(chapter)}</span>` : '') +
      (action ? `<span class="reader-cover-note">${esc(action)} ↗</span>` : '');
  }

  entryMessage(text) {
    const status = this.find('.reader-entry p');
    status.textContent = text;
    status.hidden = !text;
  }

  message(text = '') {
    const status = this.find('.reader-message');
    status.textContent = text;
    status.hidden = !text;
  }

  setLayout(reading) {
    this.dialog.dataset.layout = reading ? 'reading' : 'closed';
    this.dialog.toggleAttribute('data-single', this.single);
    this.book.style.setProperty('--columns', reading && !this.single ? 2 : 1);
    this.dialog.style.setProperty('--ratio', reading ? this.volume?.aspect || .73 : .73);
    this.book.style.setProperty('--zoom', reading ? this.zoom : 1);
    this.coverButton.hidden = reading;
    this.find('.reader-pages').hidden = !reading;
    this.find('.reader-entry').hidden = reading;
  }

  async fly(rect, reverse) {
    if (!rect || reduce.matches || !rect.width || !rect.height) return;
    const desk = this.book.getBoundingClientRect();
    const displaced = `translate(${rect.left - desk.left}px, ${rect.top - desk.top}px) scale(${rect.width / desk.width}, ${rect.height / desk.height}) rotateY(-14deg)`;
    const frames = [{transform: displaced, opacity: .76}, {transform: 'none', opacity: 1}];
    const flight = this.book.animate(reverse ? frames.reverse() : frames, {duration: 560, easing: 'cubic-bezier(.24,.72,.26,1)', fill: 'both'});
    this.book.style.transformOrigin = 'top left';
    try { await flight.finished; } catch { /* Leaving the view can interrupt the animation. */ }
    flight.cancel();
    this.book.style.removeProperty('transform-origin');
  }

  recenter(from) {
    if (reduce.matches) return;
    const to = this.book.getBoundingClientRect();
    const offset = from.left + from.width / 2 - to.left - to.width / 2;
    const top = from.top - to.top;
    this.book.animate([{transform: `translate(${offset}px,${top}px) scale(${from.height / to.height})`}, {transform: 'none'}],
      {duration: 430, easing: 'cubic-bezier(.22,.73,.22,1)'});
  }

  pageLabel(page) {
    const printed = this.volume.printed_pages[page];
    return printed == null ? `PDF page ${page}` : `printed page ${printed} (PDF ${page})`;
  }

  chapterAt(page) {
    return this.volume.contents.filter(item => item.page != null && item.page <= page).sort((a,b) => b.page - a.page)[0];
  }

  paintSheet(sheet, page, animated = false) {
    const key = `${page}/${this.dpi}/${animated}`;
    if (sheet.dataset.key === key) return;
    sheet.dataset.key = key;
    sheet.replaceChildren();
    if (page === 'cover' || page === 'back') {
      const artwork = document.createElement('div');
      artwork.className = 'reader-cover-art';
      artwork.innerHTML = this.coverMarkup(this.volume.title, page === 'back');
      sheet.append(artwork);
      return;
    }
    if (!page) {
      const endpaper = document.createElement('div');
      endpaper.className = 'reader-inside';
      endpaper.textContent = this.volume.title;
      sheet.append(endpaper);
      return;
    }
    const image = new Image();
    image.alt = animated ? '' : this.pageLabel(page);
    image.hidden = true;
    const state = document.createElement('div');
    state.className = 'reader-sheet-state';
    if (!animated) state.textContent = 'Loading page…';
    sheet.append(state, image);
    this.media.texture(page, this.dpi).then(url => {
      if (sheet.dataset.key !== key || !sheet.isConnected) return;
      image.addEventListener('load', () => { image.hidden = false; state.remove(); }, {once: true});
      image.src = url;
    }).catch(error => {
      if (error.name === 'AbortError' || !state.isConnected || animated) return;
      state.innerHTML = '<span>This page could not load.</span><button type="button" class="reader-button" data-reader="retry-page">Try again</button>';
      state.querySelector('button').dataset.page = page;
    });
  }

  paintPages([left, right]) {
    for (const [side, page] of [['left', left], ['right', right]]) {
      const leaf = this.find(`.reader-page.${side}`);
      leaf.dataset.number = page ?? '';
      this.paintSheet(leaf.firstElementChild, page);
    }
  }

  showSpread() {
    this.setLayout(true);
    this.paintPages(spread(this.page, this.total, this.single));
    this.updateControls();
    this.syncText();
    this.prefetch(this.page);
  }

  prefetch(page) {
    clearTimeout(this.prefetchTimer);
    this.prefetchTimer = setTimeout(() => {
      if (this.turn || this.closing || this.phase !== 'reading') return;
      for (const number of [page - 2, page - 1, page + 1, page + 2]) {
        if (this.validPage(number)) this.media.texture(number, this.dpi).catch(() => {});
      }
    }, 200);
  }

  updateControls() {
    const pages = spread(this.page, this.total, this.single).filter(Boolean);
    const current = pages.length === 2 ? `PDF pages ${pages.join('–')} of ${this.total}` : `PDF page ${this.page} of ${this.total}`;
    const printed = this.volume.printed_pages[this.page];
    this.find('#reader-location').textContent = current + (printed != null ? ` · printed ${printed}` : '');
    this.find('.reader-book').style.setProperty('--stack-left', `${2 + 4 * this.page / this.total}px`);
    this.find('.reader-book').style.setProperty('--stack-right', `${2 + 4 * (1 - this.page / this.total)}px`);
    this.slider.value = this.page;
    this.slider.setAttribute('aria-valuetext', this.pageLabel(this.page));
    this.pageInput.value = this.page;
    this.pageInput.removeAttribute('aria-invalid');
    this.control('zoom-reset').textContent = `${Math.round(this.zoom * 100)}%`;
    this.control('zoom-in').disabled = this.zoom >= 2.5;
    this.control('zoom-out').disabled = this.zoom <= 1;
    this.control('first').disabled = this.page === 1;
    this.control('last').disabled = this.page === this.total;
    const previousLabel = pages[0] === 1 ? 'Close front cover' : 'Previous spread';
    const nextLabel = pages.at(-1) === this.total ? 'Turn to back cover' : 'Next spread';
    this.control('previous').setAttribute('aria-label', previousLabel);
    this.control('previous-corner').setAttribute('aria-label', previousLabel);
    this.control('next').setAttribute('aria-label', nextLabel);
    this.control('next-corner').setAttribute('aria-label', nextLabel);
    this.find('.reader-corner-previous').textContent = pages[0] === 1 ? 'Front cover' : 'Previous';
    const ribbon = this.control('mark');
    const bookmarked = this.marks.has(this.page);
    ribbon.setAttribute('aria-pressed', String(bookmarked));
    ribbon.setAttribute('aria-label', `${bookmarked ? 'Remove bookmark from' : 'Bookmark'} PDF page ${this.page}`);
    ribbon.style.right = !this.single && pages[0] === this.page && pages[0] !== 1 ? '55%' : '9%';
    this.find('.reader-marks').innerHTML = [...this.marks.keys()].map(page => `<i style="left:${(page - 1) / Math.max(1, this.total - 1) * 100}%"></i>`).join('');
  }

  async syncText() {
    const pages = [...this.dialog.querySelectorAll('.reader-page[data-number]')];
    for (const page of pages) {
      const sheet = page.firstElementChild;
      sheet.querySelector('.reader-text-layer')?.remove();
      const number = Number(page.dataset.number);
      if (!this.selecting || !number || page.getClientRects().length === 0) continue;
      this.media.words(number).then(data => {
        if (!sheet.isConnected || !this.selecting || this.turn || Number(page.dataset.number) !== number) return;
        sheet.querySelector('.reader-text-layer')?.remove();
        if (data.words.length) sheet.append(this.media.textLayer(data));
        else if (number === this.page) this.message('This page has no selectable text. Its textbook image is still available.');
      }).catch(() => {
        if (sheet.isConnected && this.selecting && number === this.page) this.message('Selectable text could not be loaded.');
      });
    }
  }

  updateSelection() {
    const selection = document.getSelection();
    const layer = selection?.anchorNode?.parentElement?.closest('.reader-text-layer');
    const endLayer = selection?.focusNode?.parentElement?.closest('.reader-text-layer');
    this.passage = layer && layer === endLayer && this.dialog.contains(layer) && String(selection).trim()
      ? {page: Number(layer.closest('.reader-page').dataset.number), quote: String(selection).trim().slice(0, 900)} : null;
    this.control('ask').hidden = !(this.passage && this.options.aiAvailable());
  }

  nextPlan(direction, forceClose = false) {
    const here = spread(this.page, this.total, this.single);
    if (this.phase !== 'reading') {
      const back = this.phase === 'back';
      return {direction: back ? -1 : 1, base: here, front: back ? 'back' : 'cover', behind: null, finish: 'reading', opens: true};
    }
    if (forceClose || direction < 0 && here[0] == null && this.page === 1) {
      return {direction: -1, base: here, front: 'cover', behind: here[this.single ? 1 : 0], finish: 'front', reversed: true};
    }
    const right = here[1];
    if (direction > 0 && (right === null || right >= this.total)) {
      return {direction: 1, base: here, front: 'back', behind: right, finish: 'back', reversed: true};
    }
    const target = direction > 0 ? right + 1 : (this.single ? this.page - 1 : here[0] - 1);
    const there = spread(target, this.total, this.single);
    return {direction, finish: 'reading', target,
      base: this.single ? there : direction > 0 ? [here[0], there[1]] : [there[0], here[1]],
      front: this.single ? this.page : here[direction > 0 ? 1 : 0],
      behind: this.single ? target : there[direction > 0 ? 0 : 1]};
  }

  startTurn(direction, {top = false, drag = false, close = false} = {}) {
    if (!this.volume || this.turn || this.closing && !close || !this.validPage(this.page)) return;
    clearTimeout(this.prefetchTimer);
    const plan = this.nextPlan(direction, close);
    this.message();
    this.find('.reader-ribbon').hidden = true;
    document.getSelection()?.removeAllRanges();
    if (plan.opens) {
      const rect = this.book.getBoundingClientRect();
      this.setLayout(true);
      if (!drag) this.recenter(rect);
    }
    this.paintPages(plan.base);
    const side = plan.finish === 'front' || plan.front === 'cover' ? 'right' :
      plan.finish === 'back' || plan.front === 'back' ? 'left' : plan.direction > 0 ? 'right' : 'left';
    this.turnLayer.classList.toggle('left', side === 'left');
    this.turnLayer.classList.toggle('right', side === 'right');
    this.turnLayer.hidden = false;
    const width = this.turnLayer.offsetWidth;
    const height = this.turnLayer.offsetHeight;
    const corner = {x: side === 'right' ? width : 0, y: top ? 0 : height};
    this.turn = {...plan, width, height, corner, progress: 0, lift: 0};
    this.paintSheet(this.turnFront.firstElementChild, plan.front, true);
    this.paintSheet(this.turnBack.firstElementChild, plan.behind, true);
    this.drawFold(0, 0);
    if (!drag) this.settleTurn(true, plan.opens || plan.reversed ? 690 : 520, true);
  }

  drawFold(progress, lift) {
    const fold = this.turn;
    if (!fold) return;
    fold.progress = progress;
    fold.lift = lift;
    const {corner, width, height, reversed} = fold;
    const fraction = reversed ? 1 - progress : progress;
    const pointer = {x: corner.x + fraction * width * (corner.x === 0 ? 2 : -2), y: corner.y + lift};
    const shape = computeFold(width, height, corner, pointer);
    this.turnFront.style.clipPath = shape.front;
    this.turnBack.style.clipPath = shape.reverse;
    this.turnBack.style.transform = shape.matrix;
    this.turnCrease.style.background = shape.crease;
    this.turnCast.style.background = shape.cast;
    this.turnShine.style.background = shape.shine;
  }

  settleTurn(commit, duration = 310, auto = false) {
    const fold = this.turn;
    if (!fold) return;
    const from = fold.progress;
    const lift = fold.lift;
    const to = commit ? 1 : 0;
    fold.animating = true;
    if (reduce.matches || this.zoom > 1.05) { this.endTurn(commit); return; }
    const start = performance.now();
    const frame = now => {
      if (this.turn !== fold) return;
      const elapsed = clamp((now - start) / duration, 0, 1);
      const movement = auto ? elapsed * elapsed * (3 - 2 * elapsed) : 1 - (1 - elapsed) ** 3;
      const bend = auto ? Math.sin(Math.PI * movement) * fold.height * (fold.corner.y === 0 ? .18 : -.18) : lift * (1 - movement);
      this.drawFold(from + (to - from) * movement, bend);
      if (elapsed < 1) this.frame = requestAnimationFrame(frame);
      else this.endTurn(commit);
    };
    this.frame = requestAnimationFrame(frame);
  }

  endTurn(commit) {
    const turn = this.turn;
    if (!turn) return;
    const previous = this.book.getBoundingClientRect();
    this.turn = null;
    this.turnLayer.hidden = true;
    this.find('.reader-ribbon').hidden = false;
    if (commit) {
      this.phase = turn.finish;
      if (turn.target) this.page = turn.target;
    }
    if (this.phase === 'reading') {
      this.showSpread();
      if (commit) this.savePosition();
      if (turn.opens && commit) this.control('next').focus({preventScroll: true});
    } else {
      this.setLayout(false);
      this.paintCover(this.phase === 'back' ? 'Reopen from the end' : `Continue from ${this.pageLabel(this.page)}`);
      if (commit && !this.closing) this.recenter(previous);
      this.coverButton.focus({preventScroll: true});
    }
    turn.done?.();
  }

  cancelTurn() {
    cancelAnimationFrame(this.frame);
    cancelAnimationFrame(this.dragFrame);
    this.dragFrame = 0;
    if (this.turn) this.endTurn(false);
    this.drag = null;
  }

  jump(page) {
    if (this.turn || !this.validPage(page)) return;
    this.page = page;
    this.phase = 'reading';
    this.showSpread();
    this.savePosition();
    if (!reduce.matches) this.find('.reader-pages').animate([{opacity: .48}, {opacity: 1}], {duration: 190, easing: 'ease-out'});
  }

  pointerDown(event) {
    if (!this.volume || this.turn || this.drag || this.zoom > 1.05 || this.selecting || this.pinch || event.button !== 0) return;
    if (!event.target.closest('.reader-book') || event.target.closest('.reader-ribbon')) return;
    const bounds = this.book.getBoundingClientRect();
    const x = event.clientX - bounds.left;
    const y = event.clientY - bounds.top;
    const control = event.target.closest('[data-turn-direction]');
    const isCorner = (x < 49 || x > bounds.width - 49) && (y < 49 || y > bounds.height - 49);
    if (this.phase === 'reading' && event.pointerType === 'mouse' && !isCorner && !control) return;
    const direction = control ? Number(control.dataset.turnDirection) :
      this.phase === 'back' || this.phase === 'reading' && x < bounds.width / 2 ? -1 : 1;
    this.drag = {id: event.pointerId, x: event.clientX, y: event.clientY, top: y < bounds.height / 2,
      direction, started: false, isCorner, control, time: performance.now(), touch: event.pointerType !== 'mouse'};
  }

  pointerMove(event) {
    const drag = this.drag;
    if (!drag || drag.id !== event.pointerId) return;
    const x = event.clientX - drag.x;
    const y = event.clientY - drag.y;
    if (!drag.started) {
      if (drag.touch) {
        if (Math.abs(y) >= 10 && Math.abs(y) >= Math.abs(x)) { this.drag = null; return; }
        if (Math.abs(x) < Math.max(12, Math.abs(y) * 1.35)) return;
        if (this.phase === 'reading' && !drag.control) drag.direction = x < 0 ? 1 : -1;
      } else if (Math.abs(x) < 7) return;
      if (x * drag.direction > 0) return;
      drag.started = true;
      this.desk.setPointerCapture(event.pointerId);
      this.startTurn(drag.direction, {top: drag.top, drag: true});
    }
    if (!this.turn) return;
    drag.progress = clamp(x * -drag.direction / (2 * this.turn.width), 0, 1);
    drag.lift = y;
    if (this.dragFrame) return;
    this.dragFrame = requestAnimationFrame(() => {
      this.dragFrame = 0;
      this.drawFold(drag.progress, drag.lift);
    });
  }

  pointerEnd(event, cancelled = false) {
    const drag = this.drag;
    if (!drag || drag.id !== event.pointerId) return;
    this.drag = null;
    if (!drag.started) {
      const still = Math.abs(event.clientX - drag.x) < 7 && Math.abs(event.clientY - drag.y) < 10;
      const atCorner = drag.control ? event.target.closest('[data-turn-direction]') === drag.control : drag.isCorner;
      if (!cancelled && still && atCorner && this.phase === 'reading') {
        this.startTurn(drag.direction, {top: drag.top});
      }
      return;
    }
    if (!this.turn) return;
    cancelAnimationFrame(this.dragFrame);
    this.dragFrame = 0;
    this.drawFold(drag.progress, drag.lift);
    this.ignoreClickUntil = performance.now() + 375;
    const speed = Math.abs(event.clientX - drag.x) / Math.max(1, performance.now() - drag.time);
    this.settleTurn(!cancelled && (this.turn.progress > .19 || this.turn.progress > .08 && speed > .58));
  }

  pinchStart(event) {
    if (this.phase !== 'reading' || this.pinch || event.touches.length !== 2) return;
    this.cancelTurn();
    const [one, two] = event.touches;
    this.pinch = {distance: Math.hypot(one.clientX - two.clientX, one.clientY - two.clientY), zoom: this.zoom};
    this.desk.addEventListener('touchmove', this.handlePinchMove, {signal: this.events.signal, passive: false});
  }

  pinchMove(event) {
    if (!this.pinch || event.touches.length !== 2) return;
    if (event.cancelable) event.preventDefault();
    const [one, two] = event.touches;
    const distance = Math.hypot(one.clientX - two.clientX, one.clientY - two.clientY);
    if (this.pinch.distance <= 0) return;
    this.pinch.nextZoom = this.pinch.zoom * distance / this.pinch.distance;
    if (this.pinchFrame) return;
    this.pinchFrame = requestAnimationFrame(() => {
      this.pinchFrame = 0;
      if (this.pinch) this.setZoom(this.pinch.nextZoom, false);
    });
  }

  pinchEnd() {
    if (!this.pinch) return;
    this.desk.removeEventListener('touchmove', this.handlePinchMove);
    cancelAnimationFrame(this.pinchFrame);
    this.pinchFrame = 0;
    if (this.pinch.nextZoom !== undefined) this.setZoom(this.pinch.nextZoom, false);
    this.pinch = null;
    this.ignoreClickUntil = performance.now() + 320;
    this.showSpread();
  }

  setZoom(zoom, refresh = true) {
    if (this.turn || this.phase !== 'reading') return;
    this.zoom = clamp(zoom, 1, 2.5);
    this.dialog.toggleAttribute('data-zoomed', this.zoom > 1.05);
    this.book.style.setProperty('--zoom', this.zoom);
    if (refresh) this.showSpread();
    else this.control('zoom-reset').textContent = `${Math.round(this.zoom * 100)}%`;
  }

  key(event) {
    if (event.isComposing) return;
    if (event.key === 'Escape') { event.preventDefault(); this.escape(); return; }
    if (event.target.matches('input, textarea, select') || this.panel.contains(event.target) || this.selecting || this.phase !== 'reading') return;
    if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      event.preventDefault();
      this.startTurn(event.key === 'ArrowRight' ? 1 : -1);
    } else if (event.key === 'Home' || event.key === 'End') {
      event.preventDefault();
      this.jump(event.key === 'Home' ? 1 : this.total);
    }
  }

  escape() {
    if (!this.panel.hidden) { this.closePanel(); return; }
    if (this.selecting) { this.toggleSelecting(); return; }
    if (this.turn) { this.cancelTurn(); return; }
    if (this.phase === 'reading') this.startTurn(-1, {close: true});
    else this.returnToShelf();
  }

  click(event) {
    const button = event.target.closest('[data-reader]');
    if (this.closing || event.target.closest('.reader-book') && performance.now() < (this.ignoreClickUntil || 0)) return;
    if (!button) {
      const leaf = event.target.closest('.reader-page');
      const page = Number(leaf?.dataset.number);
      if (!this.turn && this.phase === 'reading' && this.validPage(page) && this.page !== page) {
        this.page = page;
        this.updateControls();
        this.savePosition();
      }
      return;
    }
    const action = button.dataset.reader;
    if (action === 'return') { this.returnToShelf(); return; }
    if (action === 'notes') { this.returnToShelf(false).then(() => this.options.notes(this.chapter)); return; }
    if (!this.volume || this.turn) return;
    switch (action) {
      case 'open': this.startTurn(this.phase === 'back' ? -1 : 1); break;
      case 'chapter-start': this.page = this.chapterStart; this.startTurn(1); break;
      case 'next': this.startTurn(1); break;
      case 'previous': this.startTurn(-1); break;
      case 'next-corner': case 'previous-corner':
        // Pointer activation shares the page-drag handler. Keep keyboard activation here.
        if (event.detail === 0) this.startTurn(Number(button.dataset.turnDirection));
        break;
      case 'first': this.jump(1); break;
      case 'last': this.jump(this.total); break;
      case 'close-cover': this.closePanel(false); this.startTurn(-1, {close: true}); break;
      case 'select': this.toggleSelecting(); break;
      case 'expanded': {
        const previous = this.book.getBoundingClientRect();
        const expanded = this.dialog.toggleAttribute('data-expanded');
        button.setAttribute('aria-pressed', String(expanded));
        button.textContent = expanded ? 'Standard view' : 'Expand';
        this.recenter(previous);
        break;
      }
      case 'zoom-out': this.setZoom(this.zoom - .25); break;
      case 'zoom-in': this.setZoom(this.zoom + .25); break;
      case 'zoom-reset': this.setZoom(1); break;
      case 'mark': this.writeBookmark(this.page, this.marks.has(this.page) ? null : ''); break;
      case 'contents': case 'bookmarks': this.openPanel(action); break;
      case 'panel-close': this.closePanel(); break;
      case 'go': this.jump(Number(button.dataset.readerPage)); this.closePanel(); break;
      case 'remove': this.writeBookmark(Number(button.dataset.page), null); break;
      case 'note-page': this.panel.querySelector('[name="note-page"]').value = button.dataset.page;
        this.panel.querySelector('[name="note"]').value = this.marks.get(Number(button.dataset.page)) || '';
        this.panel.querySelector('[name="note"]').focus(); break;
      case 'retry-page': {
        const sheet = button.closest('.reader-sheet');
        sheet.removeAttribute('data-key');
        this.paintSheet(sheet, Number(button.dataset.page));
        break;
      }
      case 'ask': {
        if (!this.passage || !this.options.aiAvailable()) break;
        const {page, quote} = this.passage;
        const context = {quote, pageLabel: this.pageLabel(page), title: this.volume.title,
          chapter: this.chapterAt(page)?.id || this.chapter, grade: this.volume.grade, subject: this.volume.subject};
        this.returnToShelf(false).then(() => this.options.ask(context));
        break;
      }
    }
  }

  submit(event) {
    event.preventDefault();
    const form = event.target;
    if (form.matches('.reader-jump')) {
      const page = this.pageInput.valueAsNumber;
      if (!this.validPage(page)) {
        this.pageInput.setAttribute('aria-invalid', 'true');
        this.message(`Enter a whole PDF page number from 1 to ${this.total}.`);
        this.pageInput.focus();
        return;
      }
      this.message();
      this.jump(page);
    } else if (form.matches('.reader-note-form')) {
      this.writeBookmark(Number(form.elements['note-page'].value), form.elements.note.value.trim());
    }
  }

  toggleSelecting() {
    this.selecting = this.dialog.toggleAttribute('data-selecting');
    document.getSelection()?.removeAllRanges();
    this.control('select').setAttribute('aria-pressed', String(this.selecting));
    this.message(this.selecting ? (this.options.aiAvailable() ? 'Select a passage to ask the AI tutor.' : 'Text can be selected and copied. AI Tutor needs a configured provider.') : '');
    this.syncText();
    this.updateSelection();
  }

  openPanel(kind, focus = true) {
    if (this.panelKind === kind && focus && !this.panel.hidden) { this.closePanel(); return; }
    this.panelKind = kind;
    this.panel.hidden = false;
    this.control('contents').setAttribute('aria-expanded', String(kind === 'contents'));
    this.control('bookmarks').setAttribute('aria-expanded', String(kind === 'bookmarks'));
    const title = kind === 'contents' ? 'Table of contents' : 'Bookmarks';
    const head = `<div class="reader-panel-header"><h2 id="reader-panel-title">${title}</h2><button class="reader-button" data-reader="panel-close" type="button" aria-label="Close ${title.toLowerCase()}">×</button></div>`;
    if (kind === 'contents') {
      this.panel.innerHTML = `${head}<ul>${this.volume.contents.map(chapter => `<li>${chapter.page
        ? `<button type="button" class="reader-button" data-reader="go" data-reader-page="${chapter.page}">${esc(chapter.title)} · PDF ${chapter.page}</button>`
        : `<p>${esc(chapter.title)} · page location unavailable</p>`}</li>`).join('')}</ul>`;
    } else {
      this.panel.innerHTML = `${head}<form class="reader-note-form"><input type="hidden" name="note-page" value="${this.page}"><label>Bookmark note<textarea name="note" maxlength="300">${esc(this.marks.get(this.page) || '')}</textarea></label><button class="reader-button primary" type="submit">Save bookmark</button></form>` +
        (this.marks.size ? `<ul>${[...this.marks].sort(([a], [b]) => a - b).map(([page, note]) => `<li>
          <button class="reader-button" type="button" data-reader="go" data-reader-page="${page}">${esc(this.pageLabel(page))}</button>
          ${this.chapterAt(page) ? `<p>${esc(this.chapterAt(page).title)}</p>` : ''}${note ? `<p>${esc(note)}</p>` : ''}
          <div class="reader-actions"><button class="reader-button" type="button" data-reader="note-page" data-page="${page}">Edit note</button><button class="reader-button" type="button" data-reader="remove" data-page="${page}">Remove</button></div></li>`).join('')}</ul>` : '<p>No bookmarks in this book yet.</p>');
    }
    if (focus) this.panel.querySelector('[data-reader="panel-close"]').focus({preventScroll: true});
  }

  closePanel(focus = true) {
    if (this.panel.hidden) return;
    const opener = this.control(this.panelKind);
    this.panel.hidden = true;
    opener.setAttribute('aria-expanded', 'false');
    if (focus) opener.focus({preventScroll: true});
  }

  writeLocal() {
    try { localStorage.setItem(storageKey(this.volume.id), JSON.stringify({page: this.page,
      bookmarks: [...this.marks].map(([page, note]) => ({page, note}))})); }
    catch { this.message('Reading progress cannot be saved in this browser.'); }
  }

  savePosition() {
    if (!this.volume) return;
    const chapter = this.chapterAt(this.page)?.id || this.chapter;
    if (chapter !== this.lastOpenedChapter) {
      this.lastOpenedChapter = chapter;
      this.options.api(`/chapters/${encodeURIComponent(chapter)}/activity`, {method: 'PUT', body: {}, keepalive: true}).catch(() => {
        if (chapter === this.lastOpenedChapter) this.lastOpenedChapter = undefined;
      });
    }
    if (!this.account) { this.writeLocal(); return; }
    this.pendingPosition = this.page;
    clearTimeout(this.saveTimer);
    this.saveTimer = setTimeout(() => this.flushPosition(), 220);
  }

  flushPosition() {
    clearTimeout(this.saveTimer);
    if (!this.pendingPosition) return this.positionQueue;
    const page = this.pendingPosition;
    this.pendingPosition = null;
    const path = `/reader/books/${this.volume.id}/position`;
    this.positionQueue = this.positionQueue.then(() => this.options.api(path, {method: 'PUT', body: {page}, keepalive: true})).catch(() => {
      if (this.dialog.open) this.message('Your reading position could not be saved.');
    });
    return this.positionQueue;
  }

  async writeBookmark(page, note) {
    if (!this.validPage(page) || this.pendingMarks.has(page)) return;
    this.pendingMarks.add(page);
    try {
      if (this.account) await this.options.api(`/reader/books/${this.volume.id}/bookmarks/${page}`, note === null ?
        {method: 'DELETE'} : {method: 'PUT', body: {note}});
      if (note === null) this.marks.delete(page);
      else this.marks.set(page, note);
      if (!this.account) this.writeLocal();
      if (this.dialog.open) {
        this.updateControls();
        if (!this.panel.hidden && this.panelKind === 'bookmarks') this.openPanel('bookmarks', false);
      }
    } catch (error) { if (this.dialog.open) this.message(error.message); }
    finally { this.pendingMarks.delete(page); }
  }

  async returnToShelf(animate = true, restore = true) {
    if (this.closing) return;
    this.closing = true;
    if (animate) await this.extraction;
    this.cancelTurn();
    this.closePanel(false);
    const saved = this.flushPosition();
    if (animate && this.phase === 'reading' && this.volume && !reduce.matches) {
      this.startTurn(-1, {close: true, drag: true});
      if (this.turn) await new Promise(resolve => {
        this.turn.done = resolve;
        this.settleTurn(true, 500, true);
      });
    }
    if (animate) await this.fly((this.sourceBook || this.origin)?.getBoundingClientRect(), true);
    this.events.abort();
    cancelAnimationFrame(this.pinchFrame);
    clearTimeout(this.prefetchTimer);
    this.media?.dispose();
    this.dialog.close();
    this.dialog.remove();
    this.sourceBook?.classList.remove('shelf-origin');
    if (restore) {
      if (this.shelf) this.shelf.scrollLeft = this.shelfScroll;
      restorePageScroll(this.scroll[1], this.scroll[0]);
      this.origin?.focus({preventScroll: true});
    }
    this.onClose();
    await saved;
  }
}
