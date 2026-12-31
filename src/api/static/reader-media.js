const cacheLimit = 16;

export class ReaderMedia {
  constructor(book) {
    this.path = `/api/reader/books/${encodeURIComponent(book)}/pages`;
    this.textures = new Map();
    this.text = new Map();
    this.controller = new AbortController();
    this.measure = document.createElement('canvas').getContext('2d');
    this.measure.font = '100px Arial';
  }

  request(url) {
    return fetch(url, {signal: this.controller.signal}).then(response => {
      if (!response.ok) throw new Error('This page is unavailable.');
      return response;
    });
  }

  texture(page, dpi) {
    const key = `${page}/${dpi}`;
    if (this.textures.has(key)) {
      const entry = this.textures.get(key);
      this.textures.delete(key);
      this.textures.set(key, entry);
      return entry.promise;
    }
    const entry = {};
    entry.promise = this.request(`${this.path}/${page}?dpi=${dpi}`).then(response => response.blob()).then(blob => {
      if (this.controller.signal.aborted) throw new DOMException('Reader closed', 'AbortError');
      entry.url = URL.createObjectURL(blob);
      for (const [oldKey, old] of this.textures) {
        if (this.textures.size <= cacheLimit) break;
        if (!old.url || oldKey === key) continue;
        URL.revokeObjectURL(old.url);
        this.textures.delete(oldKey);
      }
      return entry.url;
    }).catch(error => {
      this.textures.delete(key);
      throw error;
    });
    this.textures.set(key, entry);
    return entry.promise;
  }

  words(page) {
    if (!this.text.has(page)) {
      this.text.set(page, this.request(`${this.path}/${page}/words`).then(response => response.json()).catch(error => {
        this.text.delete(page);
        throw error;
      }));
      if (this.text.size > 8) this.text.delete(this.text.keys().next().value);
    }
    return this.text.get(page);
  }

  textLayer(data) {
    const layer = document.createElement('div');
    layer.className = 'reader-text-layer';
    layer.style.setProperty('--text-ratio', data.aspect);
    const words = data.words.map(([x, y, width, height, value]) => {
      const span = document.createElement('span');
      span.textContent = value + ' ';
      span.style.left = `${100 * x}%`;
      span.style.top = `${100 * y}%`;
      span.style.fontSize = `${100 * height}cqh`;
      const expected = this.measure.measureText(value).width / 100 * height;
      if (expected > 0) span.style.transform = `scaleX(${width * data.aspect / expected})`;
      return span;
    });
    layer.append(...words);
    return layer;
  }

  dispose() {
    this.controller.abort();
    for (const {url} of this.textures.values()) if (url) URL.revokeObjectURL(url);
    this.textures.clear();
    this.text.clear();
  }
}
