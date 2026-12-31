// The corner constraint and half-plane fold adapt ShadcnSpace's MIT-licensed Book Page Curl.
// Source: https://shadcnspace.com/r/animation-01.json

export function constrain(x, y, width, height, corner) {
  const left = corner.x === 0;
  const top = corner.y === 0;
  let horizontal = left ? width - x : x;
  let vertical = Math.min(height, top ? height - y : y);
  const radius = Math.hypot(horizontal, vertical - height);
  if (radius > width) {
    horizontal *= width / radius;
    vertical = height + (vertical - height) * width / radius;
  }
  const diagonal = Math.hypot(width, height);
  const distance = Math.hypot(horizontal, vertical);
  if (distance > diagonal) {
    horizontal *= diagonal / distance;
    vertical *= diagonal / distance;
  }
  return {x: left ? width - horizontal : horizontal, y: top ? height - vertical : vertical};
}

export function clipHalf(points, nx, ny, k, folded) {
  const side = ([x, y]) => x * nx + y * ny - k;
  const inside = value => folded ? value > 0 : value <= 0;
  const output = [];
  points.forEach((point, index) => {
    const next = points[(index + 1) % points.length];
    const here = side(point);
    const there = side(next);
    if (inside(here)) output.push(point);
    if (inside(here) !== inside(there)) {
      const position = here / (here - there);
      output.push([point[0] + (next[0] - point[0]) * position, point[1] + (next[1] - point[1]) * position]);
    }
  });
  return output;
}

function polygon(points) {
  return points.length < 3 ? 'polygon(0 0, 0 0, 0 0)' :
    `polygon(${points.map(([x, y]) => `${x.toFixed(2)}px ${y.toFixed(2)}px`).join(', ')})`;
}

export function computeFold(width, height, corner, pointer) {
  const point = constrain(pointer.x, pointer.y, width, height, corner);
  const dx = corner.x - point.x;
  const dy = corner.y - point.y;
  const distance = Math.hypot(dx, dy);
  if (distance < .5) return {front: 'none', reverse: polygon([]), matrix: 'none', crease: 'none', cast: 'none', shine: 'none'};
  const nx = dx / distance;
  const ny = dy / distance;
  const middle = ((corner.x + point.x) * nx + (corner.y + point.y) * ny) / 2;
  const page = [[0, 0], [width, 0], [width, height], [0, height]];
  const front = clipHalf(page, nx, ny, middle, false);
  // Mirroring the reverse's local coordinates before reflection keeps its text readable.
  const reverse = clipHalf(page, nx, ny, middle, true).map(([x, y]) => [width - x, y]);
  const angle = Math.atan2(nx, -ny) * 180 / Math.PI;
  const stop = middle - (width * nx + height * ny) / 2 + (width * Math.abs(nx) + height * Math.abs(ny)) / 2;
  const reverseAngle = Math.atan2(-nx, -ny) * 180 / Math.PI;
  const reverseStop = stop - width * nx;
  const depth = Math.min(distance / 75, (2 * width - distance) / 28, 1);
  const opacity = Math.max(0, depth);
  return {
    front: polygon(front), reverse: polygon(reverse),
    matrix: `matrix(${2 * nx * nx - 1}, ${2 * nx * ny}, ${-2 * nx * ny}, ${1 - 2 * ny * ny}, ${width * (1 - 2 * nx * nx) + 2 * middle * nx}, ${-2 * nx * ny * width + 2 * middle * ny})`,
    crease: `linear-gradient(${angle}deg, transparent ${stop - 30}px, rgb(44 30 19 / ${opacity * .29}) ${stop}px, transparent ${stop + 2}px)`,
    cast: `linear-gradient(${angle}deg, transparent ${stop - 2}px, rgb(42 30 19 / ${opacity * .27}) ${stop}px, transparent ${stop + 35}px)`,
    shine: `linear-gradient(${reverseAngle}deg, transparent ${reverseStop - 16}px, rgb(49 37 26 / ${opacity * .14}) ${reverseStop - 3}px, rgb(255 252 238 / ${opacity * .49}) ${reverseStop + 4}px, transparent ${reverseStop + 37}px)`,
  };
}
