/* Timeline virtualizzata: overlay viewport-only per date/ore/tick
   Dipende da window.state { pxPerMinute, datasetStartEpochMs } popolato da grid.js.
*/
import { TIMELINE_CONFIG } from './config/timeline.config.js';

(function () {
  function pickStepMins(ppm, targetPx = 90) {
    const safePpm = Math.max(1, ppm);
    const targetStep = Math.max(1, Math.round(targetPx / safePpm));
    const candidates = [5, 10, 15, 20, 30, 60, 120];
    return candidates.reduce((acc, cur) => Math.abs(cur - targetStep) < Math.abs(acc - targetStep) ? cur : acc, candidates[0]);
  }

  function ensureClip(rowEl) {
    if (!rowEl) return null;
    const doc = rowEl.ownerDocument;
    const existingHeight = rowEl.getBoundingClientRect().height || rowEl.offsetHeight || 0;
    let clip = rowEl.parentElement;
    if (!clip || !clip.classList || !clip.classList.contains('tlClip')) {
      clip = doc.createElement('div');
      clip.className = 'tlClip';
      clip.style.position = 'relative';
      clip.style.overflow = 'visible';
      if (existingHeight) clip.style.height = `${existingHeight}px`;
      rowEl.parentNode.insertBefore(clip, rowEl);
      clip.appendChild(rowEl);
    } else {
      clip.style.position = 'relative';
      clip.style.overflow = 'visible';
      if (existingHeight) clip.style.height = `${existingHeight}px`;
    }
    rowEl.style.visibility = 'hidden';
    rowEl.style.opacity = '0';
    return clip;
  }

  function ensureOverlay(clip, className) {
    if (!clip) return null;
    let overlay = clip.querySelector(`.${className}`);
    if (!overlay) {
      overlay = clip.ownerDocument.createElement('div');
      overlay.className = `tlOverlay ${className}`;
      overlay.style.position = 'absolute';
      overlay.style.inset = '0';
      overlay.style.pointerEvents = 'none';
      clip.appendChild(overlay);
    }
    return overlay;
  }

  function fmtHHMM(ts) {
    const d = new Date(ts);
    return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  }

  function fmtYMD(ts) {
    const d = new Date(ts);
    return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}`;
  }

  function getViewportInfo(scroller, getState) {
    const state = (typeof getState === 'function' ? getState() : window.state) || {};
    const pxPerMinute = Number(state.pxPerMinute) || 5;
    const dataStart = Number(state.datasetStartEpochMs) || 0;
    const rawWidth = scroller.clientWidth || scroller.offsetWidth || 0;
    const scrollLeft = scroller.scrollLeft || 0;
    const labelWidth = Number(state.channelLabelWidthPx) || 0;
    const effectiveWidth = Math.max(0, rawWidth - labelWidth);
    const effectiveScroll = Math.max(0, scrollLeft - labelWidth);
    const viewStart = dataStart + (effectiveScroll / pxPerMinute) * 60_000;
    const viewEnd = viewStart + (effectiveWidth / pxPerMinute) * 60_000;
    return { pxPerMinute, dataStart, width: rawWidth, effectiveWidth, scrollLeft, effectiveScroll, labelWidth, viewStart, viewEnd };
  }

  function renderTicks({ overlay, scroller, getState }) {
    const info = getViewportInfo(scroller, getState);
    const ppm = info.pxPerMinute;
    const W = info.effectiveWidth;
    const offset = info.labelWidth;
    overlay.style.width = `${W}px`;
    overlay.style.transform = offset ? `translateX(${offset}px)` : 'translateX(0px)';
    if (ppm <= 0 || W <= 0) {
      overlay.textContent = '';
      return;
    }

    const viewStart = info.viewStart;
    const viewEnd = info.viewEnd;

    overlay.textContent = '';
    const frag = overlay.ownerDocument.createDocumentFragment();
    const baseStep = (TIMELINE_CONFIG.baseStepMinutes || 5) * 60_000;

    let t = Math.floor(viewStart / baseStep) * baseStep;
    if (((t - viewStart) / 60_000) * ppm < -10) t += baseStep;

    for (; t <= viewEnd; t += baseStep) {
      const x = Math.round(((t - viewStart) / 60_000) * ppm);
      const overscanT = TIMELINE_CONFIG.ticksOverscanPixels ?? TIMELINE_CONFIG.overscanPixels ?? 20;
      if (x < -overscanT || x > W + overscanT) continue;
      const tick = overlay.ownerDocument.createElement('div');
      tick.className = 'tlTick';
      tick.style.left = `${x}px`;
      const mins = new Date(t).getMinutes();
      if (mins === 0) tick.classList.add('h');
      else if (mins % 30 === 0) tick.classList.add('m30');
      else if (mins % 15 === 0) tick.classList.add('m15');
      else tick.classList.add('m5');
      frag.appendChild(tick);
    }
    overlay.appendChild(frag);
  }

  function renderHours({ overlay, scroller, getState }) {
    const info = getViewportInfo(scroller, getState);
    const ppm = info.pxPerMinute;
    const W = info.effectiveWidth;
    const offset = info.labelWidth;
    overlay.style.width = `${W}px`;
    overlay.style.transform = offset ? `translateX(${offset}px)` : 'translateX(0px)';
    if (ppm <= 0 || W <= 0) {
      overlay.textContent = '';
      return;
    }

    const viewStart = info.viewStart;
    const viewEnd = info.viewEnd;

    overlay.textContent = '';
    const frag = overlay.ownerDocument.createDocumentFragment();
    const step = 60 * 60_000;

    let t = Math.floor(viewStart / step) * step;
    if (((t - viewStart) / 60_000) * ppm < -10) t += step;

    for (; t <= viewEnd; t += step) {
      const x = Math.round(((t - viewStart) / 60_000) * ppm);
      const overscanH = TIMELINE_CONFIG.hoursOverscanPixels ?? TIMELINE_CONFIG.ticksOverscanPixels ?? TIMELINE_CONFIG.overscanPixels ?? 20;
      if (x < -overscanH || x > W + overscanH) continue;

      const lab = overlay.ownerDocument.createElement('div');
      lab.className = 'tlLabel hour';
      lab.textContent = fmtHHMM(t);
      lab.style.left = `${x}px`;

      frag.appendChild(lab);
    }
    overlay.appendChild(frag);
  }

  function renderDates({ overlay, scroller, getState }) {
    const info = getViewportInfo(scroller, getState);
    const ppm = info.pxPerMinute;
    const W = info.effectiveWidth;
    const offset = info.labelWidth;
    overlay.style.width = `${W}px`;
    overlay.style.transform = offset ? `translateX(${offset}px)` : 'translateX(0px)';
    if (ppm <= 0 || W <= 0) {
      overlay.textContent = '';
      return;
    }

    const viewStart = info.viewStart;
    const viewEnd = info.viewEnd;

    overlay.textContent = '';
    const frag = overlay.ownerDocument.createDocumentFragment();

    const dayMs = 24 * 60 * 60_000;
    const startDate = new Date(viewStart);
    startDate.setHours(0, 0, 0, 0);
    let t = startDate.getTime();
    if (((t - viewStart) / 60_000) * ppm < -10) t += dayMs;

    for (; t <= viewEnd; t += dayMs) {
      const x = Math.round(((t - viewStart) / 60_000) * ppm);
      const overscanD = TIMELINE_CONFIG.dateOverscanPixels ?? TIMELINE_CONFIG.overscanPixels ?? 40;
      if (x < -overscanD || x > W + overscanD) continue;

      const lab = overlay.ownerDocument.createElement('div');
      lab.className = 'tlLabel date';
      lab.textContent = fmtYMD(t);
      lab.style.left = `${x}px`;

      frag.appendChild(lab);
    }
    overlay.appendChild(frag);
  }

  function attach(scroller, clip, renderFn, getState) {
    let raf = 0;
    function onScroll() {
      if (raf) return;
      raf = requestAnimationFrame(() => {
        raf = 0;
        clip.style.width = (scroller.clientWidth || scroller.offsetWidth || 0) + 'px';
        renderFn({ scroller, getState });
      });
    }
    scroller.addEventListener('scroll', onScroll, { passive: true });
    addEventListener('resize', onScroll);
    onScroll();
    return () => {
      scroller.removeEventListener('scroll', onScroll);
      removeEventListener('resize', onScroll);
    };
  }

  function init(opts) {
    const getStateFn = typeof opts.getState === 'function' ? opts.getState : (() => window.state || {});
    const scroller = typeof opts.scroller === 'string' ? document.querySelector(opts.scroller) : opts.scroller;
    if (!scroller) {
      console.warn('TimelineVirtual: scroller non trovato');
      return { destroy() {} };
    }

    let destroyHandlers = [];

    const dateRow = opts.dateRow ? document.querySelector(opts.dateRow) : null;
    if (dateRow) {
      const clip = ensureClip(dateRow);
      const overlay = ensureOverlay(clip, 'ovDate');
      destroyHandlers.push(attach(scroller, clip, ctx => renderDates({ overlay, scroller: ctx.scroller, getState: ctx.getState }), getStateFn));
    }

    const hoursRow = opts.hoursRow ? document.querySelector(opts.hoursRow) : null;
    if (hoursRow) {
      const clip = ensureClip(hoursRow);
      const overlay = ensureOverlay(clip, 'ovHours');
      destroyHandlers.push(attach(scroller, clip, ctx => renderHours({ overlay, scroller: ctx.scroller, getState: ctx.getState }), getStateFn));
    }

    const ticksRow = opts.ticksRow ? document.querySelector(opts.ticksRow) : null;
    if (ticksRow) {
      const clip = ensureClip(ticksRow);
      const overlay = ensureOverlay(clip, 'ovTicks');
      destroyHandlers.push(attach(scroller, clip, ctx => renderTicks({ overlay, scroller: ctx.scroller, getState: ctx.getState }), getStateFn));
    }

    return {
      destroy() {
        destroyHandlers.forEach(fn => fn());
        destroyHandlers = [];
      }
    };
  }

  window.TimelineVirtual = { init };
})();

