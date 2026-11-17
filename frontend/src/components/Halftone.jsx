import React, { useEffect, useRef } from 'react';

/*
 * Procedural halftone / line art for the public pages, drawn on a canvas.
 * Each variant maps a point (x, y in -1..1, time t) to an intensity 0..1; dots are
 * sized by that intensity. 'lines' draws flowing horizontal strokes instead of dots.
 * Animation pauses off screen and is disabled for reduced-motion users.
 */

const shapes = {
  sphere(x, y, t) {
    const cx = Math.sin(t * 0.25) * 0.08, cy = Math.cos(t * 0.2) * 0.06;
    const d = Math.hypot(x - cx, y - cy) / 0.78;
    if (d > 1) return 0;
    const light = 0.55 + 0.45 * ((-(x - cx) * 0.6 - (y - cy) * 0.7) / 0.78 + Math.sqrt(1 - d * d)) / 1.6;
    return Math.max(0, Math.min(1, light));
  },
  ring(x, y, t) {
    const r = Math.hypot(x, y);
    const angle = Math.atan2(y, x) + t * 0.3;
    const band = 1 - Math.abs(r - 0.6) / 0.24;
    return band > 0 ? band * (0.55 + 0.45 * Math.sin(angle * 2)) : 0;
  },
  ellipse(x, y, t) {
    const rx = x * Math.cos(0.6) - y * Math.sin(0.6), ry = x * Math.sin(0.6) + y * Math.cos(0.6);
    const d = Math.hypot(rx / 0.5, ry / 0.85);
    return d < 1 ? (1 - d * 0.7) * (0.7 + 0.3 * Math.sin(t * 0.6 + rx * 4)) : 0;
  },
  star(x, y, t) {
    const r = Math.hypot(x, y), a = Math.atan2(y, x) + t * 0.15;
    const edge = 0.32 + 0.5 * Math.pow(Math.abs(Math.cos(a * 3)), 6);
    return r < edge ? 1 - r / edge * 0.6 : 0;
  },
  terrain(x, y, t) {
    const v = Math.sin(x * 3.1 + t * 0.4) * Math.cos(y * 2.3 - t * 0.3) + Math.sin((x + y) * 4 + t * 0.2) * 0.5;
    const blob = Math.exp(-((x + 0.35) ** 2 + (y - 0.2) ** 2) * 2.2) + Math.exp(-((x - 0.55) ** 2 + (y + 0.35) ** 2) * 3);
    return Math.max(0, Math.min(1, (v + 1.5) / 3 * 0.35 + blob * 0.75));
  },
};

function cssColor(element, value) {
  if (!value || !value.startsWith('--')) return value || '#888';
  return getComputedStyle(element).getPropertyValue(value).trim() || '#888';
}

export default function Halftone({ variant = 'sphere', color = '--ink', spacing = 9, className = '', animate = true, label }) {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const context = canvas.getContext('2d');
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let frame = 0, visible = true, width = 0, height = 0, start = performance.now();

    const resize = () => {
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      width = canvas.clientWidth; height = canvas.clientHeight;
      canvas.width = Math.max(1, Math.round(width * ratio)); canvas.height = Math.max(1, Math.round(height * ratio));
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
    };

    const draw = (now) => {
      const t = (now - start) / 1000;
      context.clearRect(0, 0, width, height);
      context.fillStyle = context.strokeStyle = cssColor(canvas, color);
      if (variant === 'lines') {
        // Flowing horizontal strokes, thicker where a slow bump passes through.
        const rows = Math.ceil(height / spacing);
        for (let row = 0; row < rows; row += 1) {
          const y0 = row * spacing + spacing / 2;
          context.beginPath();
          for (let x = 0; x <= width; x += 8) {
            const nx = x / width - 0.5, ny = y0 / height - 0.5;
            const bump = Math.exp(-((nx - 0.25 * Math.sin(t * 0.15)) ** 2 * 6 + (ny - 0.1) ** 2 * 3));
            const y = y0 + Math.sin(nx * 6 + t * 0.5 + ny * 4) * 10 * bump + bump * 26 * Math.sin(ny * 9 + t * 0.3);
            if (x === 0) context.moveTo(x, y); else context.lineTo(x, y);
          }
          context.globalAlpha = 0.18 + 0.32 * Math.abs(Math.sin(row * 0.37 + t * 0.2));
          context.lineWidth = 1 + 2.2 * Math.abs(Math.sin(row * 0.21 + t * 0.12));
          context.stroke();
        }
        context.globalAlpha = 1;
      } else {
        const shape = shapes[variant] || shapes.sphere;
        const size = Math.min(width, height);
        for (let py = spacing / 2; py < height; py += spacing) {
          for (let px = spacing / 2; px < width; px += spacing) {
            const value = shape((px - width / 2) / (size / 2), (py - height / 2) / (size / 2), t);
            if (value <= 0.02) continue;
            context.beginPath();
            context.arc(px, py, (spacing / 2) * Math.min(1, value) * 0.95, 0, Math.PI * 2);
            context.fill();
          }
        }
      }
      if (animate && !reduced && visible) frame = requestAnimationFrame(draw);
    };

    resize();
    draw(performance.now());
    const observer = new IntersectionObserver(([entry]) => {
      const was = visible;
      visible = entry.isIntersecting;
      if (visible && !was && animate && !reduced) frame = requestAnimationFrame(draw);
    });
    observer.observe(canvas);
    const onResize = () => { resize(); if (!animate || reduced) draw(performance.now()); };
    window.addEventListener('resize', onResize);
    const themeWatcher = new MutationObserver(() => { if (!animate || reduced) draw(performance.now()); });
    themeWatcher.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      themeWatcher.disconnect();
      window.removeEventListener('resize', onResize);
    };
  }, [variant, color, spacing, animate]);

  return <canvas ref={canvasRef} className={className} role={label ? 'img' : undefined} aria-label={label} aria-hidden={label ? undefined : true} />;
}
