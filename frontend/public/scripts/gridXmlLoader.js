// Loader client-side per EPG XMLTV gz supportati dalla griglia.
(function (global) {
  const DATE_RE = /^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})(?:\s*([+-]\d{4}))?/;

  function parseDate(raw) {
    if (!raw) return { text: '', epoch: NaN };
    const match = DATE_RE.exec(raw.trim());
    if (!match) return { text: raw, epoch: NaN };
    const year = Number(match[1]);
    const month = Number(match[2]) - 1;
    const day = Number(match[3]);
    const hour = Number(match[4]);
    const minute = Number(match[5]);
    const second = Number(match[6]);
    const offset = match[7] || '+0000';
    const sign = offset.startsWith('-') ? -1 : 1;
    const offHours = Number(offset.slice(1, 3));
    const offMinutes = Number(offset.slice(3, 5));
    const offsetMs = sign * (offHours * 60 + offMinutes) * 60000;
    const utcMs = Date.UTC(year, month, day, hour, minute, second) - offsetMs;
    return { text: raw, epoch: utcMs };
  }

  async function decodeGzip(buffer) {
    if (typeof DecompressionStream === 'function') {
      const blob = new Blob([buffer]);
      const stream = blob.stream().pipeThrough(new DecompressionStream('gzip'));
      return new Response(stream).text();
    }
    throw new Error('Questo browser non supporta la decompressione gzip nativa.');
  }

  async function fetchXmlText(url, options) {
    const res = await fetch(url, options);
    if (!res.ok) throw new Error(`Download fallito (${res.status})`);
    const buffer = await res.arrayBuffer();
    let xml = '';
    const contentType = res.headers.get('content-type') || '';
    const looksXml = contentType.includes('xml');
    if (looksXml) {
      xml = new TextDecoder('utf-8').decode(buffer);
    } else {
      try {
        xml = await decodeGzip(buffer);
      } catch (err) {
        const decoded = new TextDecoder('utf-8').decode(buffer);
        if (decoded.trim().startsWith('<tv')) {
          xml = decoded;
        } else {
          throw err;
        }
      }
    }
    if (!xml.trim().startsWith('<')) throw new Error('Impossibile interpretare il feed come XML.');
    return xml;
  }

  function parseXmlTv(xmlText) {
    const parser = new DOMParser();
    const doc = parser.parseFromString(xmlText, 'application/xml');
    const parseError = doc.querySelector('parsererror');
    if (parseError) throw new Error(parseError.textContent || 'XML non valido');

    const channels = [];
    doc.querySelectorAll('tv > channel').forEach((node) => {
      const id = node.getAttribute('id') || '';
      if (!id) return;
      const displayNode = node.querySelector('display-name');
      const iconNode = node.querySelector('icon');
      channels.push({
        id,
        'display-name': displayNode ? (displayNode.textContent || '').trim() : id,
        icon: iconNode ? (iconNode.getAttribute('src') || '') : ''
      });
    });

    const programmes = {};
    doc.querySelectorAll('tv > programme').forEach((node) => {
      const channelId = node.getAttribute('channel') || '';
      if (!channelId) return;
      const start = node.getAttribute('start') || '';
      const stop = node.getAttribute('stop') || '';
      const startInfo = parseDate(start);
      const stopInfo = parseDate(stop);
      if (!Number.isFinite(startInfo.epoch) || !Number.isFinite(stopInfo.epoch)) return;
      if (stopInfo.epoch <= startInfo.epoch) return;
      const titleNode = node.querySelector('title');
      const descNode = node.querySelector('desc');
      const iconNode = node.querySelector('icon');
      const episodeNode = node.querySelector('episode-num');
      const categories = Array.from(node.querySelectorAll('category'))
        .map((cat) => (cat.textContent || '').trim())
        .filter(Boolean);
      const entry = {
        channel: channelId,
        start,
        stop,
        start_epoch: startInfo.epoch,
        stop_epoch: stopInfo.epoch,
        title: titleNode ? (titleNode.textContent || '').trim() : '',
        desc: descNode ? (descNode.textContent || '').trim() : '',
        category: categories[0] || '',
        'episode-num': episodeNode ? (episodeNode.textContent || '').trim() : '',
        system: episodeNode ? (episodeNode.getAttribute('system') || '') : '',
        icon: iconNode ? (iconNode.getAttribute('src') || '') : ''
      };
      if (!programmes[channelId]) programmes[channelId] = [];
      programmes[channelId].push(entry);
    });

    Object.values(programmes).forEach((list) => {
      list.sort((a, b) => a.start_epoch - b.start_epoch);
    });

    const tvNode = doc.querySelector('tv');
    const meta = {
      generated: tvNode ? tvNode.getAttribute('generator-info-creation') || new Date().toISOString() : new Date().toISOString(),
      feeds: []
    };

    return { meta, channels, programmes };
  }

  async function loadFromGzip(url, options) {
    const xml = await fetchXmlText(url, options);
    return parseXmlTv(xml);
  }

  global.GridXmlLoader = {
    loadFromGzip,
    parseXmlTv,
    fetchXmlText
  };
})(typeof window !== 'undefined' ? window : globalThis);
