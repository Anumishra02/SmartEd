const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');

function scrollShelf(viewport, left) {
  viewport.scrollBy({left, behavior: reduceMotion.matches ? 'instant' : 'smooth'});
}

function keepBookInView(book) {
  const viewport = book.closest('.shelf-viewport');
  const bounds = viewport.getBoundingClientRect();
  const cover = book.getBoundingClientRect();
  if (cover.left < bounds.left + 8) scrollShelf(viewport, cover.left - bounds.left - 8);
  else if (cover.right > bounds.right - 8) scrollShelf(viewport, cover.right - bounds.right + 8);
}

function showCover(book, open) {
  book.toggleAttribute('data-open', open);
  book.querySelector('.book-select').setAttribute('aria-expanded', String(open));
  book.querySelector('.book-read').hidden = !open;
}

function selectBook(button, open) {
  const book = button.closest('.shelf-book');
  const other = book.parentElement.querySelector('[data-open]');
  if (other && other !== book) showCover(other, false);
  showCover(book, open);
}

export function bindBookshelves(library, renderShelves, takeBook) {
  const query = library.querySelector('#library-query');
  const results = library.querySelector('#chapter-results');
  const status = library.querySelector('#library-status');
  const shelves = new WeakMap();
  const observer = new ResizeObserver(entries => {
    const viewports = new Set(entries.map(({target}) => target.closest('.shelf-viewport')));
    viewports.forEach(viewport => {
      const shelf = shelves.get(viewport);
      if (!shelf) return;
      shelf.limit = viewport.scrollWidth - viewport.clientWidth;
      shelf.element.toggleAttribute('data-scrollable', shelf.limit > 1);
      updateArrows(viewport, shelf);
    });
  });

  function updateArrows(viewport, shelf) {
    const position = viewport.scrollLeft;
    const atStart = position <= 1;
    const atEnd = shelf.limit - position <= 1;
    if (shelf.earlier.disabled !== atStart) shelf.earlier.disabled = atStart;
    if (shelf.later.disabled !== atEnd) shelf.later.disabled = atEnd;
  }

  function update() {
    observer.disconnect();
    const {html, count} = renderShelves(query.value);
    results.innerHTML = html;
    status.textContent = `${count} ${count === 1 ? 'chapter' : 'chapters'} available.`;
    results.querySelectorAll('.shelf-viewport').forEach(viewport => {
      const element = viewport.closest('.subject-shelf');
      const shelf = {element, limit: 0, earlier: element.querySelector('[data-shelf-scroll="-1"]'),
        later: element.querySelector('[data-shelf-scroll="1"]')};
      shelves.set(viewport, shelf);
      viewport.addEventListener('scroll', () => updateArrows(viewport, shelf), {passive: true});
      observer.observe(viewport);
      observer.observe(viewport.firstElementChild);
    });
  }

  query.addEventListener('input', update);
  results.addEventListener('click', event => {
    const arrow = event.target.closest('[data-shelf-scroll]');
    const book = event.target.closest('.book-select, .book-read');
    if (arrow) {
      const viewport = arrow.closest('.subject-shelf').querySelector('.shelf-viewport');
      scrollShelf(viewport, Number(arrow.dataset.shelfScroll) * viewport.clientWidth * .72);
    } else if (book) {
      event.preventDefault();
      takeBook(book.closest('.shelf-book').dataset.chapter, book);
    }
  });
  results.addEventListener('focusin', event => {
    const button = event.target.closest('.book-select');
    if (!button) return;
    const row = button.closest('.shelf-books');
    row.querySelector('.book-select[tabindex="0"]')?.setAttribute('tabindex', '-1');
    button.tabIndex = 0;
    keepBookInView(button.closest('.shelf-book'));
  });
  results.addEventListener('keydown', event => {
    const book = event.target.closest('.shelf-book');
    if (!book || event.isComposing) return;
    const openBook = book.parentElement.querySelector('[data-open]');
    if (event.key === 'Escape' && openBook) {
      event.preventDefault();
      showCover(openBook, false);
      book.querySelector('.book-select').focus({preventScroll: true});
      return;
    }
    if (!event.target.matches('.book-select')) return;
    const buttons = [...book.parentElement.querySelectorAll('.book-select')];
    const position = buttons.indexOf(event.target);
    const targets = {ArrowLeft: position - 1, ArrowRight: position + 1, Home: 0, End: buttons.length - 1};
    if (!Object.hasOwn(targets, event.key)) return;
    event.preventDefault();
    const next = buttons[Math.max(0, Math.min(targets[event.key], buttons.length - 1))];
    if (next !== event.target && openBook) selectBook(next, true);
    next.focus({preventScroll: true});
  });
  results.addEventListener('transitionend', event => {
    if (event.propertyName === 'flex-basis' && event.target.matches('.shelf-book[data-open]')) keepBookInView(event.target);
  });

  update();
  return () => observer.disconnect();
}
