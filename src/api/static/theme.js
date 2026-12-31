(() => {
  const key = 'smarted-appearance';
  const root = document.documentElement;
  const system = matchMedia('(prefers-color-scheme: light)');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let preference = null;
  let motion;
  let playback;

  function usePreference(value) {
    preference = value === 'light' || value === 'dark' ? value : null;
  }

  function apply(light, animate = false) {
    root.dataset.theme = light ? 'light' : 'dark';
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', light ? '#edf3f6' : '#071724');
    document.querySelector('[data-theme-toggle]')?.setAttribute('aria-checked', String(light));
    if (!motion) return;
    const destination = light ? 0 : motion.duration();
    playback?.kill();
    playback = undefined;
    if (!animate || reduced.matches) motion.seek(destination);
    else if (motion.time() !== destination) playback = motion.tweenTo(destination, {ease: 'none', lazy: false});
  }

  function createTimeline(gsap, button) {
    const sun = button.querySelector('.theme-sun');
    const moon = button.querySelector('.theme-moon');
    const glide = gsap.parseEase('power3.inOut');
    const settle = gsap.parseEase('sine.inOut');
    const edgeTime = .13;
    const give = .025;
    // The same easing gives a small anticipation and settle in either direction.
    const lensEase = progress => {
      if (progress < edgeTime) return -give * settle(progress / edgeTime);
      if (progress > 1 - edgeTime) return 1 + give * settle((1 - progress) / edgeTime);
      return -give + (1 + 2 * give) * glide((progress - edgeTime) / (1 - 2 * edgeTime));
    };

    // Seed the light endpoint so early frames rewind to the same values after a dark startup.
    gsap.set(root, {'--theme-light': '100%'});
    gsap.set(button, {'--lens-position': 0, '--lens-strain': 0, '--optics': 0});
    gsap.set(sun, {opacity: 1, scale: 1, rotation: 0});
    gsap.set(moon, {opacity: 0, scale: .57, rotation: 48});

    return gsap.timeline({paused: true, defaults: {ease: 'power2.inOut'}})
      .to(root, {'--theme-light': '0%', duration: .47}, .025)
      .to(button, {'--lens-position': 1, duration: .46, ease: lensEase}, .03)
      .to(button, {'--optics': 1, duration: .52, ease: 'sine.inOut'}, 0)
      .to(button, {'--lens-strain': 1, duration: .055, ease: 'power2.out'}, 0)
      .to(button, {'--lens-strain': 0, duration: .13}, .055)
      .to(button, {'--lens-strain': .36, duration: .085}, .38)
      .to(button, {'--lens-strain': 0, duration: .055, ease: 'power2.out'}, .465)
      .to(sun, {opacity: 0, scale: .57, rotation: -45, duration: .23}, .075)
      .to(moon, {opacity: 1, scale: 1, rotation: 0, duration: .23}, .20);
  }

  const selectedTheme = () => preference === null ? system.matches : preference === 'light';

  try { usePreference(localStorage.getItem(key)); } catch { /* Storage can be unavailable. */ }
  apply(selectedTheme());
  document.addEventListener('DOMContentLoaded', () => {
    const button = document.querySelector('[data-theme-toggle]');
    if (window.gsap && button) {
      // Initialize every tween before its first interaction, including a saved light theme.
      motion = createTimeline(window.gsap, button).progress(1);
    }
    apply(selectedTheme());
  });

  document.addEventListener('click', event => {
    if (!event.target.closest('[data-theme-toggle]')) return;
    const light = root.dataset.theme !== 'light';
    preference = light ? 'light' : 'dark';
    try { localStorage.setItem(key, preference); } catch { /* The current page still remembers the choice. */ }
    apply(light, true);
  });
  window.addEventListener('storage', event => {
    if (event.key !== key && event.key !== null) return;
    usePreference(event.newValue);
    apply(selectedTheme(), true);
  });
  system.addEventListener('change', () => { if (preference === null) apply(selectedTheme(), true); });
  reduced.addEventListener('change', () => { if (reduced.matches) apply(selectedTheme()); });
})();
