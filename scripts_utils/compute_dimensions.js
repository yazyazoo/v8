const fs = require('fs');
const path = require('path');

const file = path.join(__dirname, '..', 'data', 'epg_merged.json');
if (!fs.existsSync(file)) {
  console.error('File non trovato:', file);
  process.exit(1);
}

const raw = fs.readFileSync(file, 'utf8');
let data;
try {
  data = JSON.parse(raw);
} catch (err) {
  console.error('Errore parsing JSON:', err.message);
  process.exit(1);
}

// numero di canali (asse Y)
const channels = Array.isArray(data.channels) ? data.channels.length : 0;

// trova min start e max end nei programmes (ms)
let minS = Number.POSITIVE_INFINITY;
let maxE = 0;
let programmeCount = 0;
if (data.programmes && typeof data.programmes === 'object') {
  for (const key of Object.keys(data.programmes)) {
    const arr = data.programmes[key];
    if (!Array.isArray(arr)) continue;
    for (const p of arr) {
  if (typeof p.start_epoch === 'number' && p.start_epoch < minS) minS = p.start_epoch;
  if (typeof p.stop_epoch === 'number' && p.stop_epoch > maxE) maxE = p.stop_epoch;
      programmeCount++;
    }
  }
}
if (!isFinite(minS) || maxE === 0) {
  console.error('Impossibile determinare intervallo temporale dai dati.');
  process.exit(1);
}

// minuti totali sull'asse X
const totalMinutes = Math.ceil((maxE - minS) / 60000);

// importa la config lato server
let config = {};
try {
  // preferisci il JSON come singola fonte di verità
  config = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'config', 'grid.config.json'), 'utf8'));
} catch (err) {
  // fallito il caricamento della config JSON -> usa valori di default vuoti
  config = {};
}

const pxPerMinBase = Number((config && config.pxPerMinBase) || 2);
const initialZoom = Number((config && config.initialZoom) || 1);
const pxPerMin = pxPerMinBase * initialZoom;
const bufferLeftMin = (Number((config && config.bufferLeftHours) || 0)) * 60;
const bufferRightMin = (Number((config && config.bufferRightHours) || 0)) * 60;

console.log('--- Risultati calcolo dimensioni griglia ---');
console.log(`canali (Y): ${channels}`);
console.log(`numero totale programmi: ${programmeCount}`);
console.log(`min start (ms): ${minS}`);
console.log(`max end   (ms): ${maxE}`);
console.log(`min start (ISO): ${new Date(minS).toISOString()}`);
console.log(`max end   (ISO): ${new Date(maxE).toISOString()}`);
console.log(`minuti totali asse X: ${totalMinutes}`);

// alcuni valori derivati utili
console.log('\n--- Valori derivati ---');
const days = (maxE - minS) / (1000 * 60 * 60 * 24);
console.log(`giorni coperti: ${days.toFixed(2)} giorni`);

// segna l'operazione come completata
  console.log('\nOperazione completata.');
