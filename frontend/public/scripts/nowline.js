(function () {
  const NOWLINE_ID = 'epg-nowline';
  const UPDATE_INTERVAL_MS = 60_000;
  const TARGET_RATIO = 0.25;

  let container;
  let virtual;
  let lineEl;
  let timerId = null;
  let initialScrollApplied = false;

  function getVirtualWidth() {
    if (!virtual) return 0;
    const inlineWidth = parseFloat(virtual.style.width);
    if (Number.isFinite(inlineWidth)) {
      return inlineWidth;
    }
    const rect = virtual.getBoundingClientRect();
    return rect.width;
  }

  function computeNowOffset(pxPerMinute, datasetStart) {
    if (!Number.isFinite(pxPerMinute) || pxPerMinute <= 0) return 0;
    if (!Number.isFinite(datasetStart)) return 0;
    const elapsedMinutes = (Date.now() - datasetStart) / 60000;
    return elapsedMinutes * pxPerMinute;
  }

  function positionNowline({ forceScroll = false } = {}) {
    if (!lineEl || !virtual) return;
    const state = window.state || {};
    const pxPerMinute = Number(state.pxPerMinute);
    const datasetStart = Number(state.datasetStartEpochMs);
    const sidebarWidth = Number(state.channelLabelWidthPx) || 0;
    const effectiveWidthOverride = Number(state.viewportWidth);

    const totalWidth = getVirtualWidth();
    let offset = computeNowOffset(pxPerMinute, datasetStart);
    if (Number.isFinite(totalWidth) && totalWidth > 0) {
      if (offset < 0) offset = 0;
      if (offset > totalWidth) offset = totalWidth;
    } else {
      offset = Math.max(0, offset);
    }

    lineEl.style.transform = `translate3d(${offset}px, 0, 0)`;

    const shouldScroll = forceScroll && !initialScrollApplied;
    if (shouldScroll && container) {
      const viewportWidth = Math.max(
        1,
        Number.isFinite(effectiveWidthOverride) && effectiveWidthOverride > 0
          ? effectiveWidthOverride
          : container.clientWidth - sidebarWidth
      );
      const desiredScroll = Math.max(0, offset - viewportWidth * TARGET_RATIO);
      container.scrollLeft = desiredScroll;
      initialScrollApplied = true;
    }
  }

  function scheduleUpdates() {
    if (timerId !== null) return;
    timerId = window.setInterval(() => positionNowline(), UPDATE_INTERVAL_MS);
  }

  function clearUpdates() {
    if (timerId !== null) {
      window.clearInterval(timerId);
      timerId = null;
    }
  }

  function initNowline() {
    if (lineEl) return true;
    container = document.getElementById('epg-container');
    virtual = document.getElementById('epg-virtual');
    if (!container || !virtual) return false;

    lineEl = document.createElement('div');
    lineEl.id = NOWLINE_ID;
    lineEl.setAttribute('aria-hidden', 'true');
    virtual.appendChild(lineEl);

    positionNowline();
    scheduleUpdates();

    container.addEventListener('scroll', () => positionNowline(), { passive: true });
    window.addEventListener('resize', () => positionNowline());
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible') {
        positionNowline();
      }
    });
    document.addEventListener('epg:diag-update', () => {
      positionNowline({ forceScroll: !initialScrollApplied });
    });
    return true;
  }

  function tryInit() {
    if (!window.state || !window.state.__ready) return;
    if (initNowline()) {
      document.removeEventListener('epg:state-ready', tryInit);
      document.removeEventListener('DOMContentLoaded', tryInit);
    }
  }

  document.addEventListener('DOMContentLoaded', tryInit);
  document.addEventListener('epg:state-ready', tryInit);
  window.addEventListener('beforeunload', clearUpdates);
})();
