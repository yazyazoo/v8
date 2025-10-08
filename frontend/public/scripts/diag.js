(function(){
  const fields = {
    totalCards: document.getElementById('diag-total-cards'),
    totalChannels: document.getElementById('diag-total-ch'),
    totalHours: document.getElementById('diag-total-hours'),
    visibleCards: document.getElementById('diag-visible-cards'),
    visibleChannels: document.getElementById('diag-visible-ch'),
    domAll: document.getElementById('diag-dom-all'),
    domReal: document.getElementById('diag-dom-real'),
  };

  function formatHours(totalHours){
    const hoursRounded = Math.round(totalHours * 10) / 10;
    const daysRounded = Math.round((totalHours / 24) * 10) / 10;
    return `hours: ${hoursRounded} (${daysRounded}d)`;
  }

  document.addEventListener('epg:diag-update', (evt) => {
    const detail = evt.detail || {};
    if(!fields.totalCards) return;

    if(Number.isFinite(detail.totalCards)) {
      fields.totalCards.textContent = `cards: ${detail.totalCards}`;
    }
    if(Number.isFinite(detail.totalChannels)) {
      fields.totalChannels.textContent = `channels: ${detail.totalChannels}`;
    }
    if(Number.isFinite(detail.totalHours)) {
      fields.totalHours.textContent = formatHours(detail.totalHours);
    }
    if(Number.isFinite(detail.visibleCards)) {
      fields.visibleCards.textContent = `visible-cards: ${detail.visibleCards}`;
    }
    if(Number.isFinite(detail.visibleChannels)) {
      fields.visibleChannels.textContent = `visible-ch: ${detail.visibleChannels}`;
    }
    if(Number.isFinite(detail.loadTimeMs)) {
      fields.domAll.textContent = `${Math.round(detail.loadTimeMs)}ms`;
    }
    if(Number.isFinite(detail.domRealCount)) {
      fields.domReal.textContent = `dom-real: ${detail.domRealCount}`;
    }
  });
})();
