const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
const desktopPointer = matchMedia('(hover: hover) and (pointer: fine)');
let scrolling;
let generation = 0;
let precisionUntil = 0;

const nativeScrollArea = 'dialog, textarea, select, [contenteditable], [data-lenis-prevent], [data-lenis-prevent-wheel], [data-lenis-prevent-vertical]';
const nativeScrollKeys = new Set(['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' ']);

function useWheelMomentum({event, deltaX, deltaY}) {
  if (event.type !== 'wheel') {
    if (event.type === 'touchstart') stopScrollMomentum();
    return false;
  }

  // WheelEvent has no hardware identifier. Favor native momentum for precision input.
  const now = performance.now();
  const horizontal = Math.abs(deltaX) >= Math.abs(deltaY);
  const pixelInput = event.deltaMode === WheelEvent.DOM_DELTA_PIXEL;
  const precise = pixelInput && (event.deltaX !== 0 || Math.abs(event.deltaY) < 40 || !Number.isInteger(event.deltaY));
  if (precise) precisionUntil = now + 200;

  if (horizontal || event.ctrlKey || event.metaKey || event.shiftKey || event.defaultPrevented || !event.cancelable ||
      pixelInput && now < precisionUntil || event.target?.closest?.(nativeScrollArea)) {
    stopScrollMomentum();
    return false;
  }
  return true;
}

async function sync() {
  const current = ++generation;
  if (reduceMotion.matches || !desktopPointer.matches) {
    scrolling?.destroy();
    scrolling = undefined;
    return;
  }
  if (scrolling) return;
  try {
    const {default: Lenis} = await import('./vendor/lenis.mjs');
    if (generation !== current) return;
    scrolling = new Lenis({
      autoRaf: true,
      lerp: .29,
      syncTouch: false,
      stopInertiaOnNavigate: true,
      virtualScroll: useWheelMomentum,
    });
  } catch {
    // Native scrolling remains available whenever the optional enhancement cannot load.
  }
}

export function startScrolling() {
  reduceMotion.addEventListener('change', sync);
  desktopPointer.addEventListener('change', sync);
  window.addEventListener('pointerdown', stopScrollMomentum, {capture: true, passive: true});
  window.addEventListener('keydown', event => {
    if (!event.defaultPrevented && nativeScrollKeys.has(event.key)) stopScrollMomentum();
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden) stopScrollMomentum(); });
  sync();
}

export function stopScrollMomentum() {
  if (scrolling?.isAnimating) scrolling.reset();
}

export function restorePageScroll(top = 0, left = 0) {
  stopScrollMomentum();
  window.scrollTo({top, left, behavior: 'instant'});
  scrolling?.reset();
}

export function animateView(view) {
  if (reduceMotion.matches) return;
  const heading = view.querySelector('.page-heading');
  heading?.animate([{opacity: .76, transform: 'translateY(3px)'}, {opacity: 1, transform: 'translateY(0)'}],
    {duration: 170, easing: 'cubic-bezier(.22,.78,.23,1)'});
}
