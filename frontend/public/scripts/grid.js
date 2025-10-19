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
  const orderPath = clientConfig.orderPath || 'data/merged_order.json';
  let orderEntries = [];
  try {
    const orderRes = await fetch(orderPath);
    if (orderRes.ok) {
      const orderJson = await orderRes.json();
      orderEntries = Array.isArray(orderJson.order) ? orderJson.order : [];
    }
  } catch (err) {
    console.warn('Impossibile caricare merged_order.json:', err);
  }
  const loadTimeMs = Math.round(((typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now()) - t0);
  const rawChannels = Array.isArray(data.channels) ? data.channels : [];
  const rankByIdExact = new Map();
  const rankByIdNormalized = new Map();
  const entryByExactId = new Map();
  const entryByNormalizedId = new Map();
  const normalizeId = (value) => {
    if (typeof value !== 'string') return '';
    return value.trim().toLowerCase();
  };
  orderEntries.forEach((entry, idx) => {
    if (!entry || !entry.id) return;
    if (!entryByExactId.has(entry.id)) {
      entryByExactId.set(entry.id, entry);
    }
    const canonicalNormalized = normalizeId(entry.id);
    if (canonicalNormalized && !entryByNormalizedId.has(canonicalNormalized)) {
      entryByNormalizedId.set(canonicalNormalized, entry);
    }
    const rankVal = Number.isFinite(entry.rank) ? entry.rank : (idx + 1_000_000);
    const ids = [entry.id];
    if (Array.isArray(entry.aliases)) {
      entry.aliases.forEach((alias) => ids.push(alias));
    }
    ids.forEach((identifier) => {
      if (typeof identifier !== 'string' || !identifier) return;
      if (!entryByExactId.has(identifier)) {
        entryByExactId.set(identifier, entry);
      }
      if (!rankByIdExact.has(identifier)) {
        rankByIdExact.set(identifier, rankVal);
      }
      const normalizedKey = normalizeId(identifier);
      if (normalizedKey && !rankByIdNormalized.has(normalizedKey)) {
        rankByIdNormalized.set(normalizedKey, rankVal);
      }
      if (normalizedKey && !entryByNormalizedId.has(normalizedKey)) {
        entryByNormalizedId.set(normalizedKey, entry);
      }
    });
  });
  const decoratedChannels = rawChannels.map((ch) => {
    if (!ch || typeof ch !== 'object') return ch;
    const channelId = ch.id;
    const normalizedId = normalizeId(channelId);
    const matchedEntry = (typeof channelId === 'string' && entryByExactId.get(channelId)) || (normalizedId ? entryByNormalizedId.get(normalizedId) : undefined);
    let rankOverride;
    if (typeof channelId === 'string' && rankByIdExact.has(channelId)) {
      rankOverride = rankByIdExact.get(channelId);
    } else {
      rankOverride = normalizedId ? rankByIdNormalized.get(normalizedId) : undefined;
    }
    const next = Object.assign({}, ch);
    if (matchedEntry) {
      Object.defineProperty(next, '__orderEntry', {
        value: matchedEntry,
        enumerable: false
      });
    }
    if (rankOverride !== undefined) {
      next.rank = rankOverride;
    }
    const pinFlag = matchedEntry ? !!matchedEntry.pin : !!ch.pin;
    const hiddenFlag = matchedEntry ? !!matchedEntry.hidden : !!ch.hidden;
    next.pin = pinFlag;
    next.hidden = hiddenFlag;
    return next;
  });
  // Modalità pipeline: usa l'ordine generato dagli output (abilita questa riga e disabilita quella sotto)
  // const channels = decoratedChannels;
  // Modalità rank (default): ordina con i rank letti da merged_order.json
  const filteredChannels = decoratedChannels.filter((ch) => !(ch && typeof ch === 'object' && ch.hidden));
  const channels = filteredChannels.slice().sort((a, b) => {
    const aPin = !!(a && a.pin);
    const bPin = !!(b && b.pin);
    if (aPin !== bPin) return aPin ? -1 : 1;
    const aRank = (a && Number.isFinite(a.rank)) ? a.rank : Number.MAX_SAFE_INTEGER;
    const bRank = (b && Number.isFinite(b.rank)) ? b.rank : Number.MAX_SAFE_INTEGER;
    if (aRank !== bRank) return aRank - bRank;
    const aName = (a && (a['display-name'] || a.name || a.id || '')).toLowerCase();
    const bName = (b && (b['display-name'] || b.name || b.id || '')).toLowerCase();
    return aName.localeCompare(bName);
  });
  const programmes = data.programmes || {};

  function getChannelName(channel){
    if (!channel || typeof channel !== 'object') return '';
    if (typeof channel['display-name'] === 'string' && channel['display-name']) return channel['display-name'];
    if (typeof channel.name === 'string' && channel.name) return channel.name;
    return channel.id || '';
  }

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

  const LOCAL_LOGO_EXTENSIONS = ['.png', '.svg', '.webp'];
  const NO_LOGO_DATA_URL = (() => {
    const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="90" viewBox="0 0 160 90"><rect width="160" height="90" rx="10" fill="#202020"/><text x="80" y="55" text-anchor="middle" font-family="Arial, sans-serif" font-size="28" fill="#f5f5f5">NO LOGO</text></svg>';
    return 'data:image/svg+xml;charset=UTF-8,' + encodeURIComponent(svg);
  })();

  function isAbsoluteAsset(url){
    if (typeof url !== 'string') return false;
    if (url.startsWith('data:') || url.startsWith('blob:')) return true;
    return /^(?:[a-z][a-z0-9+.-]*:)?\/\//i.test(url);
  }

  function resolveAssetUrl(pathValue){
    if (!pathValue || isAbsoluteAsset(pathValue)) {
      return pathValue;
    }
    try {
      const baseHref = (typeof document !== 'undefined' && document.baseURI) ? document.baseURI : (typeof window !== 'undefined' && window.location ? window.location.href : undefined);
      if (baseHref) {
        const candidate = pathValue.replace(/^\.\//, '');
        return new URL(candidate, baseHref).href;
      }
    } catch (err) {
      // ignore and fallback below
    }
    if (pathValue.startsWith('./') || pathValue.startsWith('/')) {
      return pathValue;
    }
    return './' + pathValue;
  }

  function buildLocalLogoCandidates(channel){
    const variants = new Set();
    const addVariant = (value) => {
      if (!value || typeof value !== 'string') return;
      const trimmed = value.trim();
      if (!trimmed) return;
      variants.add(trimmed);
      const collapsed = trimmed.replace(/\s+/g, '');
      if (collapsed && collapsed !== trimmed) {
        variants.add(collapsed);
      }
      const lower = trimmed.toLowerCase();
      if (lower) {
        variants.add(lower);
        const lowerCollapsed = lower.replace(/\s+/g, '');
        if (lowerCollapsed && lowerCollapsed !== lower) {
          variants.add(lowerCollapsed);
        }
      }
    };
    if (channel && typeof channel.id === 'string') {
      addVariant(channel.id);
    }
    const displayName = getChannelName(channel);
    if (displayName) {
      addVariant(displayName);
    }
    const orderEntry = channel && channel.__orderEntry;
    if (orderEntry) {
      if (typeof orderEntry.id === 'string') {
        addVariant(orderEntry.id);
      }
      if (Array.isArray(orderEntry.aliases)) {
        orderEntry.aliases.forEach(addVariant);
      }
    }
    if (channel && Array.isArray(channel.aliases)) {
      channel.aliases.forEach(addVariant);
    }
    const normalized = normalizeId(channel && channel.id ? channel.id : '');
    if (normalized) {
      addVariant(normalized);
    }
    const paths = [];
    const seen = new Set();
    variants.forEach((base) => {
      const safeBase = base.replace(/[\\/]+/g, '_');
      LOCAL_LOGO_EXTENSIONS.forEach((ext) => {
        const fileName = safeBase.endsWith(ext) ? safeBase : safeBase + ext;
        const encoded = 'logos/' + encodeURIComponent(fileName);
        if (!seen.has(encoded)) {
          seen.add(encoded);
          paths.push(encoded);
        }
      });
    });
    return paths;
  }

  function setChannelIcon(imgEl, channel){
    const remote = channel && typeof channel.icon === 'string' ? channel.icon.trim() : '';
    const localCandidates = buildLocalLogoCandidates(channel);
    const candidates = [];
    if (remote) {
      candidates.push(remote);
    }
    localCandidates.forEach((cand) => candidates.push(cand));
    let candidateIndex = 0;
    const tried = new Set();
    const applyNextCandidate = () => {
      while (candidateIndex < candidates.length){
        const candidate = candidates[candidateIndex++];
        if (!candidate || tried.has(candidate)) continue;
        tried.add(candidate);
        let resolved = candidate;
        if (!isAbsoluteAsset(candidate)) {
          resolved = resolveAssetUrl(candidate) || candidate;
        }
        if (resolved && !tried.has(resolved)) {
          tried.add(resolved);
        }
        imgEl.src = resolved;
        return true;
      }
      imgEl.src = NO_LOGO_DATA_URL;
      return false;
    };
    function handleError(){
      const currentSrc = imgEl.getAttribute('src') || '';
      if (currentSrc === NO_LOGO_DATA_URL) {
        imgEl.removeEventListener('error', handleError);
        return;
      }
      if (currentSrc) {
        tried.add(currentSrc);
      }
      if (!applyNextCandidate()) {
        imgEl.removeEventListener('error', handleError);
      }
    }
    imgEl.addEventListener('error', handleError);
    applyNextCandidate();
  }

  // Parametri (da calcoli precedenti)
  // valori da config
  const pxPerMinBase = Number(clientConfig.pxPerMinBase) || 2;
  let zoom = Number(clientConfig.initialZoom) || 1;
  let pxPerMin = pxPerMinBase * zoom;
  // le dimensioni preferiscono i valori presenti nella config se disponibili
  const rowHeight = Number((clientConfig.styles && clientConfig.styles.sizes && clientConfig.styles.sizes.rowHeight) || clientConfig.rowHeight);
  const sidebarWidth = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--sidebar-width')) || 0;
  
  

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

  if (typeof window !== 'undefined') {
    const prevState = window.state || {};
    window.state = Object.assign(prevState, {
      pxPerMinute: pxPerMin,
      datasetStartEpochMs: minStart,
      channelLabelWidthPx: sidebarWidth
    });
    if (!prevState.__ready) {
      window.state.__ready = true;
      document.dispatchEvent(new CustomEvent('epg:state-ready'));
    }
  }

  const totalMinutes = Math.ceil((maxEnd - minStart)/60000);
  const totalWidth = totalMinutes * pxPerMin;
  const totalHeight = channels.length * rowHeight;

  // totali statici calcolati una sola volta
  const totalCardsStatic = Object.values(programmes).reduce((s,a)=>s+(Array.isArray(a)?a.length:0),0);

  const container = document.getElementById('epg-container');
  const virtual = document.getElementById('epg-virtual');
  const sidebar = document.getElementById('channel-sidebar');

  if (sidebar) {
    sidebar.innerHTML = '';
    const frag = document.createDocumentFragment();
    channels.forEach((ch) => {
      const label = document.createElement('div');
      label.className = 'channel-label';
      label.setAttribute('data-channel-id', ch.id);
      label.style.height = rowHeight + 'px';

      const rankVal = (ch && typeof ch.rank !== 'undefined') ? ch.rank : null;
      if (rankVal !== null) {
        const rankBadge = document.createElement('span');
        rankBadge.className = 'label-rank';
        rankBadge.textContent = String(rankVal);
        label.appendChild(rankBadge);
      }

      const iconEl = document.createElement('img');
      iconEl.className = 'label-icon';
      iconEl.alt = getChannelName(ch) || ch.id || '';
      iconEl.loading = 'lazy';
      iconEl.decoding = 'async';
      setChannelIcon(iconEl, ch);
      label.appendChild(iconEl);

      const text = document.createElement('span');
      text.className = 'label-text';
      const displayName = getChannelName(ch);
      text.textContent = displayName || ch.id;

      label.appendChild(text);
      frag.appendChild(label);
    });
    sidebar.appendChild(frag);
  }


  // imposta le dimensioni virtuali
  function updateVirtualSize(){
    pxPerMin = pxPerMinBase * zoom;
    const w = Math.max(Math.ceil(((maxEnd - minStart)/60000) * pxPerMin), 1);
    if (typeof window !== 'undefined' && window.state) {
      window.state.pxPerMinute = pxPerMin;
    }
    const h = channels.length * rowHeight;
    virtual.style.width = w + 'px';
    virtual.style.height = h + 'px';
    if (sidebar) {
      if (sidebarWidth > 0) {
        sidebar.style.width = sidebarWidth + 'px';
      } else {
        sidebar.style.removeProperty('width');
      }
      sidebar.style.height = h + 'px';
    }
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
    const effectiveWidthPx = Math.max(0, (viewport.width || 0) - sidebarWidth);
    const effectiveScrollPx = Math.max(0, viewport.x || 0);
    const viewStartMs = minStart + (effectiveScrollPx / pxPerMin) * 60000;
    const viewEndMs = minStart + ((effectiveScrollPx + effectiveWidthPx) / pxPerMin) * 60000;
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
          const visibleLeft = Math.max(x, effectiveScrollPx);
          const visibleRight = Math.min(x+width, effectiveScrollPx + effectiveWidthPx);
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
  // notifica la diagnostica
    const visibleCards = items.length;
    const visibleChannels = resVisibleRows(items);
    const totalHours = (maxEnd - minStart) / 3600000;
    const detail = {
      totalCards: totalCardsStatic,
      totalChannels: channels.length,
      totalHours,
      totalDays: totalHours / 24,
      visibleCards,
      visibleChannels,
      loadTimeMs,
      domRealCount
    };
    document.dispatchEvent(new CustomEvent('epg:diag-update', { detail }));
  }

  function resVisibleRows(items){
    const set = new Set();
    for(const it of items) set.add(it.channelIndex);
    return set.size;
  }

  // viewport iniziale centrato sul momento attuale
  function initialViewportForNow(containerW, containerH){
    const now = Date.now();
    const centerX = ((now - minStart)/60000) * pxPerMin;
    const effectiveWidth = Math.max(0, containerW - sidebarWidth);
    const maxScroll = Math.max(0, totalWidth - effectiveWidth);
    const desired = Math.round(centerX - effectiveWidth / 2);
    const x = Math.max(0, Math.min(desired, maxScroll));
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
    const res = computeVisibleItems(viewport, 0);
    render(res.items);
    if (typeof window !== 'undefined') {
      const effectiveWidthPx = Math.max(0, viewport.width - sidebarWidth);
      const effectiveScrollPx = Math.max(0, viewport.x);
      const viewportStartMs = minStart + (effectiveScrollPx / pxPerMin) * 60000;
      window.state = Object.assign(window.state || {}, {
        pxPerMinute: pxPerMin,
        datasetStartEpochMs: minStart,
        channelLabelWidthPx: sidebarWidth,
        viewportStartMs,
        viewportX: effectiveScrollPx,
        viewportWidth: effectiveWidthPx
      });
    }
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
