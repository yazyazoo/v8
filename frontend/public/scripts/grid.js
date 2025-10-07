// Griglia virtualizzata minimale (nessun canvas). Stile semplice e minimale.
(async function(){
  const t0 = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
  // carica la config client (JSON) in modo che i valori non siano hardcoded
  const cfgRes = await fetch('config/grid.config.json');
  const clientConfig = await cfgRes.json();
  // Imposta la variabile CSS --card-height dal valore di config
  if (clientConfig.cardHeight) {
    document.documentElement.style.setProperty('--card-height', clientConfig.cardHeight + 'px');
  }

  // gli stili sono forniti dai token CSS in styles/tokens/ - non applicarli dal config

  const dataPath = clientConfig.dataPath || 'frontend/public/data/epg_merged.json';
  const res = await fetch(dataPath);
  const data = await res.json();
  const loadTimeMs = Math.round(((typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now()) - t0);
  const channels = Array.isArray(data.channels) ? data.channels : [];
  const programmes = data.programmes || {};

  function getStartMs(programme){
    if (!programme || typeof programme !== 'object') return NaN;
    const value = typeof programme.start_epoch === 'number' ? programme.start_epoch : programme.s;
    return typeof value === 'number' ? value : NaN;
  }
  function getStopMs(programme){
    if (!programme || typeof programme !== 'object') return NaN;
    const value = typeof programme.stop_epoch === 'number' ? programme.stop_epoch : programme.e;
    return typeof value === 'number' ? value : NaN;
  }
  function getTitle(programme){
    return (programme && (programme.title ?? programme.t)) || '';
  }
  function getDesc(programme){
    return (programme && (programme.desc ?? programme.d)) || '';
  }
  function getIcon(programme){
    return (programme && (programme.icon ?? programme.i)) || '';
  }

  // Parametri (da calcoli precedenti)
  // valori da config
  const pxPerMinBase = Number(clientConfig.pxPerMinBase) || 2;
  let zoom = Number(clientConfig.initialZoom) || 1;
  let pxPerMin = pxPerMinBase * zoom;
  // le dimensioni preferiscono i valori presenti nella config se disponibili
  const rowHeight = Number((clientConfig.styles && clientConfig.styles.sizes && clientConfig.styles.sizes.rowHeight) || clientConfig.rowHeight);
  const diagHeight = Number((clientConfig.styles && clientConfig.styles.sizes && clientConfig.styles.sizes.diagHeight) || clientConfig.diagHeight);
  const channelLabelWidth = Number((clientConfig.styles && clientConfig.styles.sizes && clientConfig.styles.sizes.channelLabelWidth) || clientConfig.channelLabelWidth);

  // calcola il min start globale
  let minStart = Infinity, maxEnd = 0;
  for (const ch of Object.keys(programmes)){
    for (const p of programmes[ch]){
      const startMs = getStartMs(p);
      const stopMs = getStopMs(p);
      if (Number.isFinite(startMs) && startMs < minStart) minStart = startMs;
      if (Number.isFinite(stopMs) && stopMs > maxEnd) maxEnd = stopMs;
    }
  }

  if (!Number.isFinite(minStart)) {
    minStart = Date.now();
  }
  if (!Number.isFinite(maxEnd) || maxEnd <= minStart) {
    maxEnd = minStart + 3600000;
  }

  const totalMinutes = Math.ceil((maxEnd - minStart)/60000);
  const totalWidth = totalMinutes * pxPerMin;
  const totalHeight = channels.length * rowHeight;

  // totali statici calcolati una sola volta
  const totalCardsStatic = Object.values(programmes).reduce((s,a)=>s+(Array.isArray(a)?a.length:0),0);

  const container = document.getElementById('epg-container');
  const virtual = document.getElementById('epg-virtual');
  const timelineStrip = document.getElementById('timeline-strip');
  const timelineContent = document.getElementById('timeline-content');
  const timelineRows = timelineContent ? {
    hours: timelineContent.querySelector('[data-row="hours"]'),
    date: timelineContent.querySelector('[data-row="date"]'),
    ticks: timelineContent.querySelector('[data-row="ticks"]')
  } : {};

  const locale = (document.documentElement && document.documentElement.lang) || (typeof navigator !== 'undefined' && navigator.language) || 'en-US';
  const dateFormatter = (typeof Intl !== 'undefined' && Intl.DateTimeFormat) ? new Intl.DateTimeFormat(locale, { weekday: 'short', day: '2-digit', month: 'short' }) : null;
  const hourFormatter = (typeof Intl !== 'undefined' && Intl.DateTimeFormat) ? new Intl.DateTimeFormat(locale, { hour: '2-digit', minute: '2-digit' }) : null;

  const HOUR_MS = 60 * 60000;
  const DAY_MS = 24 * 60 * 60000;
  const FIVE_MIN_MS = 5 * 60000;

  function getTimelineHeight(){
    return timelineStrip ? timelineStrip.offsetHeight : 0;
  }

  // imposta le dimensioni virtuali
  function updateVirtualSize(){
    pxPerMin = pxPerMinBase * zoom;
    const w = Math.max(Math.ceil(((maxEnd - minStart)/60000) * pxPerMin), 1);
    const h = channels.length * rowHeight;
    virtual.style.width = w + 'px';
    virtual.style.height = h + 'px';
  }
  updateVirtualSize();

  // pool di elementi
  const pool = [];
  let domRealCount = 0; // conteggio reale degli elementi DOM .card
  const cardMap = new Map(); // key -> elemento per lookup veloce

  function createCard(){
    const el = document.createElement('div');
    el.className = 'card';
    el.style.willChange = 'transform';
    el.innerHTML = '<div class="title"></div>';
  // memorizza l'elemento titolo interno per aggiornamenti più veloci
    el._title = el.querySelector('.title');
    return el;
  }

  function borrow(){
    return pool.length ? pool.pop() : createCard();
  }
  function release(el){
    pool.push(el);
  }

  // calcola gli elementi visibili (riutilizzando l'algoritmo precedente)
  // calcola la visibilità con buffer (orizzontale in minuti, verticale per righe)
  function computeVisibleItems(viewport, timelineOffset){
    const viewStartMs = minStart + (viewport.x / pxPerMin) * 60000;
    const viewEndMs = minStart + ((viewport.x + viewport.width) / pxPerMin) * 60000;
  // applica i buffer dalla config client (ore -> minuti)
    const bufferLeftMin = (Number(clientConfig.bufferLeftHours) || 0) * 60;
    const bufferRightMin = (Number(clientConfig.bufferRightHours) || 0) * 60;
    const rowsBuffer = Number(clientConfig.rowsBuffer) || 0;

    const bufferedViewStartMs = viewStartMs - bufferLeftMin*60000;
    const bufferedViewEndMs = viewEndMs + bufferRightMin*60000;

    const timelinePad = Math.max(0, timelineOffset || 0);
    const adjustedY = Math.max(0, viewport.y - timelinePad);
    const effectiveHeight = Math.max(0, viewport.height - timelinePad);
    let effectiveViewEnd = adjustedY + effectiveHeight;
    if (effectiveViewEnd <= adjustedY) effectiveViewEnd = adjustedY + rowHeight;
    const visibleRowStart = Math.max(0, Math.floor((adjustedY / rowHeight) - rowsBuffer));
    let visibleRowEnd = Math.min(channels.length-1, Math.floor((effectiveViewEnd / rowHeight) + rowsBuffer));
    if (visibleRowEnd < visibleRowStart) visibleRowEnd = visibleRowStart;

    const items = [];
    function lowerBoundByStart(arr, targetMs){
      let lo=0, hi=arr.length;
      while(lo<hi){
        const mid=(lo+hi)>>1;
        const midStart = getStartMs(arr[mid]);
        const cmpStart = Number.isFinite(midStart) ? midStart : 0;
        if(cmpStart < targetMs) lo = mid+1; else hi = mid;
      }
      return lo;
    }

    for(let row=visibleRowStart; row<=visibleRowEnd; row++){
      const ch = channels[row];
      const arr = Array.isArray(programmes[ch.id]) ? programmes[ch.id] : [];
      if(!arr.length) continue;
      let idx = lowerBoundByStart(arr, viewStartMs);
      idx = Math.max(0, idx-1);
      for(let i=idx;i<arr.length;i++){
        const p = arr[i];
        const startMs = getStartMs(p);
        const stopMs = getStopMs(p);
        if(!Number.isFinite(startMs) || !Number.isFinite(stopMs)) continue;
        if(startMs > viewEndMs) break;
        if(stopMs > bufferedViewStartMs && startMs < bufferedViewEndMs){
          const x = ((startMs - minStart)/60000) * pxPerMin;
          const width = ((stopMs - startMs)/60000) * pxPerMin;
          const y = row * rowHeight;
          const visibleLeft = Math.max(x, viewport.x);
          const visibleRight = Math.min(x+width, viewport.x+viewport.width);
          const visibleWidth = Math.max(0, visibleRight-visibleLeft);
          const title = getTitle(p);
          const desc = getDesc(p);
          const icon = getIcon(p);
          items.push({channelId: ch.id,channelIndex:row,programmeIndex:i,startMs,stopMs,title,desc,icon,x,width,y,height:rowHeight,visibleWidth});
        }
      }
    }

    return {totalWidth: parseInt(virtual.style.width,10), totalHeight: parseInt(virtual.style.height,10), items, visibleRowStart, visibleRowEnd};
  }

  function updateTimeline(viewport){
    if(!timelineStrip || !timelineContent) return;
    if(!Number.isFinite(minStart) || !Number.isFinite(maxEnd)) return;
    const pxPerMs = pxPerMin / 60000;
    const bufferMs = 30 * 60000;
    const viewportStartMs = minStart + (viewport.x / pxPerMin) * 60000;
    let startMs = viewportStartMs;
    let visibleDurationMs = (viewport.width / pxPerMin) * 60000;
    if(!Number.isFinite(visibleDurationMs) || visibleDurationMs <= 0){
      visibleDurationMs = 2 * HOUR_MS;
    }
    let endMs = startMs + visibleDurationMs;
    startMs = Math.max(minStart, startMs - bufferMs);
    endMs = Math.min(maxEnd, endMs + bufferMs);
    if(endMs - startMs < FIVE_MIN_MS){
      endMs = Math.min(maxEnd, startMs + FIVE_MIN_MS);
    }
    if(endMs <= startMs) return;
    const virtualWidth = parseInt(virtual.style.width, 10) || virtual.offsetWidth || Math.max(1, viewport.width);
    timelineContent.style.width = `${virtualWidth}px`;
    timelineContent.style.transform = 'translateX(0)';
    if (typeof window !== 'undefined') {
      window.__timelineState = {startMs, endMs, viewportStartMs, pxPerMin};
    }
    renderTimelineDates(startMs, endMs, pxPerMs);
    renderTimelineHours(startMs, endMs, pxPerMs);
    renderTimelineTicks(startMs, endMs, pxPerMs);
  }


  function renderTimelineDates(startMs, endMs, pxPerMs){
    const row = timelineRows.date;
    if(!row) return;
    const fragment = document.createDocumentFragment();
    const baseOffset = Number(channelLabelWidth) || 0;
    let cursor = Math.floor(startMs / DAY_MS) * DAY_MS;
    if(cursor > startMs) cursor -= DAY_MS;
    while(cursor < endMs){
      const next = cursor + DAY_MS;
      const segmentStart = Math.max(cursor, startMs);
      const segmentEnd = Math.min(next, endMs);
      if(segmentEnd > segmentStart){
        const label = document.createElement('div');
        label.className = 'timeline-label timeline-label-date';
        const center = segmentStart + ((segmentEnd - segmentStart) / 2);
        label.style.left = `${baseOffset + ((center - minStart) * pxPerMs)}px`;
        label.textContent = formatDateLabel(segmentStart, segmentEnd);
        fragment.appendChild(label);
      }
      cursor = next;
    }
    row.replaceChildren(fragment);
  }


  function renderTimelineHours(startMs, endMs, pxPerMs){
    const row = timelineRows.hours;
    if(!row) return;
    const fragment = document.createDocumentFragment();
    const baseOffset = Number(channelLabelWidth) || 0;
    let current = Math.floor(startMs / HOUR_MS) * HOUR_MS;
    if(current > startMs) current -= HOUR_MS;
    while(current <= endMs + HOUR_MS){
      const left = baseOffset + ((current - minStart) * pxPerMs);
      const label = document.createElement('div');
      label.className = 'timeline-hour';
      label.style.left = `${left}px`;
      label.textContent = formatHourLabel(current);
      fragment.appendChild(label);
      current += HOUR_MS;
    }
    row.replaceChildren(fragment);
  }


  function renderTimelineTicks(startMs, endMs, pxPerMs){
    const row = timelineRows.ticks;
    if(!row) return;
    const fragment = document.createDocumentFragment();
    const baseOffset = Number(channelLabelWidth) || 0;
    let current = Math.floor(startMs / FIVE_MIN_MS) * FIVE_MIN_MS;
    if(current > startMs) current -= FIVE_MIN_MS;
    while(current <= endMs + FIVE_MIN_MS){
      const left = baseOffset + ((current - minStart) * pxPerMs);
      const tick = document.createElement('div');
      tick.className = `timeline-tick ${tickClassForMs(current)}`;
      tick.style.left = `${left}px`;
      fragment.appendChild(tick);
      current += FIVE_MIN_MS;
    }
    row.replaceChildren(fragment);
  }


  function formatDateLabel(startMs, endMs){
    if(dateFormatter){
      const startLabel = dateFormatter.format(new Date(startMs));
      const endLabel = dateFormatter.format(new Date(endMs - 1));
      return startLabel === endLabel ? startLabel : `${startLabel} | ${endLabel}`;
    }
    const startDate = new Date(startMs);
    const endDate = new Date(endMs - 1);
    const startLabel = `${String(startDate.getDate()).padStart(2, '0')}/${String(startDate.getMonth() + 1).padStart(2, '0')}`;
    if(startDate.toDateString() === endDate.toDateString()) return startLabel;
    const endLabel = `${String(endDate.getDate()).padStart(2, '0')}/${String(endDate.getMonth() + 1).padStart(2, '0')}`;
    return `${startLabel}-${endLabel}`;
  }

  function formatHourLabel(ms){
    if(hourFormatter) return hourFormatter.format(new Date(ms));
    const date = new Date(ms);
    const hh = String(date.getHours()).padStart(2, '0');
    const mm = String(date.getMinutes()).padStart(2, '0');
    return `${hh}:${mm}`;
  }

  function tickClassForMs(ms){
    const date = new Date(ms);
    const minutes = date.getMinutes();
    if(minutes === 0) return 'tick-60';
    if(minutes % 30 === 0) return 'tick-30';
    if(minutes % 15 === 0) return 'tick-15';
    return 'tick-5';
  }

  // funzione di render: riutilizza i nodi DOM
  function render(items){
  // marca tutti gli elementi usati per essere rilasciati (itera i figli per velocità)
    for(const el of virtual.children){
      if(!el.classList || !el.classList.contains('card')) continue;
      el._seen = false;
    }

    for(const it of items){
      const key = `${it.channelIndex}:${it.programmeIndex}`;
      let el = cardMap.get(key);
      if(!el){
        el = borrow();
        el.setAttribute('data-ch',it.channelIndex);
        el.setAttribute('data-p',it.programmeIndex);
        virtual.appendChild(el);
        cardMap.set(key, el);
        domRealCount++;
      }
      el._seen = true;
      el.style.width = Math.max(1, Math.round(it.width)) + 'px';
      el.style.transform = `translate3d(${Math.round(it.x)}px, ${Math.round(it.y)}px, 0)`;
      if(el._title) el._title.textContent = it.title || '';
    }

  // rilascia gli elementi non visti
    for(const el of Array.from(virtual.children)){
      if(!el.classList || !el.classList.contains('card')) continue;
      if(!el._seen){
        const key = `${el.getAttribute('data-ch')}:${el.getAttribute('data-p')}`;
        cardMap.delete(key);
        el.remove();
        release(el);
        domRealCount--;
      }
    }
  // aggiorna la diagnostica
    updateDiag(items.length, resVisibleRows(items));
  }

  function resVisibleRows(items){
    const set = new Set();
    for(const it of items) set.add(it.channelIndex);
    return set.size;
  }

  function updateDiag(visibleCards, visibleChannels){
  // aggiornamenti DOM memorizzati per la diagnostica
    const el = id => document.getElementById(id);
  // totalCards è statico (calcolato una sola volta più sotto)
    el('diag-total-cards').textContent = `cards: ${totalCardsStatic}`;
    el('diag-total-ch').textContent = `channels: ${channels.length}`;
    const hours = ((maxEnd-minStart)/1000/3600);
  const hoursRounded = Math.round(hours*10)/10; // 1 decimale
  const daysRounded = Math.round((hours/24)*10)/10; // giorni con 1 decimale
    el('diag-total-hours').textContent = `hours: ${hoursRounded} (${daysRounded}d)`;
    el('diag-visible-cards').textContent = `visible-cards: ${visibleCards}`;
    el('diag-visible-ch').textContent = `visible-ch: ${visibleChannels}`;
    el('diag-dom-all').textContent = `${loadTimeMs}ms`;
    el('diag-dom-real').textContent = `dom-real: ${domRealCount}`;
  }

  // viewport iniziale centrato sul momento attuale
  function initialViewportForNow(containerW, containerH){
    const now = Date.now();
    const centerX = ((now - minStart)/60000) * pxPerMin;
    const x = Math.max(0, Math.round(centerX - containerW/2));
    const y = 0; // top channels
    return {x,y,width:containerW,height:containerH};
  }

  // paint iniziale
  function refresh(){
    let width = container.clientWidth;
    let height = container.clientHeight;
    if((!width || !height) && container.getBoundingClientRect){
      const rect = container.getBoundingClientRect();
      if(!width) width = rect.width;
      if(!height) height = rect.height;
    }
    if(!width){
      width = window.innerWidth || document.documentElement.clientWidth || document.body.clientWidth || 0;
    }
    if(!height){
      height = window.innerHeight || document.documentElement.clientHeight || document.body.clientHeight || 0;
    }
    if(!width || !height){
      return;
    }
    const viewport = {x: container.scrollLeft, y: container.scrollTop, width, height};
    const timelineOffset = getTimelineHeight();
    const res = computeVisibleItems(viewport, timelineOffset);
    render(res.items);
    updateTimeline(viewport);
  }

  // imposta lo scroll iniziale per centrare
  requestAnimationFrame(()=>{
    const vp = initialViewportForNow(container.clientWidth, container.clientHeight);
    container.scrollLeft = vp.x;
    container.scrollTop = vp.y;
    refresh();
  });

  // gestore scroll con throttling tramite requestAnimationFrame
  let scheduled = false;
  container.addEventListener('scroll',()=>{
    if(!scheduled){
      scheduled = true;
      requestAnimationFrame(()=>{ scheduled = false; refresh(); });
    }
  },{passive:true});

  window.addEventListener('resize', () => {
    refresh();
  });

})();
