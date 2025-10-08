/**
 * scripts/gen_theme_css.js
 * -----------------------
 * Utility opzionale per trasformare un semplice JSON di colori
 * in un file CSS pronto sotto `frontend/public/styles/tokens/` contenente
 * solo custom properties CSS (:root { --var: value; }).
 *
 * Quando usarlo:
 * - in una pipeline di build/deploy per generare automaticamente
 *   il CSS dai valori JSON (utile con hosting statico), oppure
 * - durante lo sviluppo con un watcher per rigenerare il CSS
 *   ogni volta che `styles/colors.json` cambia.
 *
 * Nota: se preferisci editare direttamente i file CSS sotto
 * `frontend/public/styles/tokens/`, questo script è superfluo e può
 * essere cancellato o semplicemente ignorato.
 */

const fs = require('fs');
const path = require('path');

const cfgPath = path.join(__dirname, '..', 'frontend', 'public', 'config', 'grid.config.json');
const colorsPath = path.join(__dirname, '..', 'frontend', 'public', 'styles', 'colors.json');
const stylesDir = path.join(__dirname, '..', 'frontend', 'public', 'styles');
const themesDir = path.join(stylesDir, 'themes');

function ensureDir(dir){ if(!fs.existsSync(dir)) fs.mkdirSync(dir, { recursive:true }); }

function writeColors(name, obj){
  const out = [':root {'];
  const mapping = {
    bgColor: '--bg-color',
    panelBg: '--panel-bg',
    accentColor: '--accent-color',
    cardBg: '--card-bg',
    cardBorder: '--card-border-color',
    mutedText: '--muted-text'
  };
  for(const k of Object.keys(mapping)){
    if(typeof obj[k] !== 'undefined') out.push(`  ${mapping[k]}: ${obj[k]};`);
  }
  out.push('}');
    ensureDir(path.join(stylesDir, 'tokens'));
    const dst = path.join(stylesDir, 'tokens', `colors.css`);
  fs.writeFileSync(dst, out.join('\n'));
  console.log('wrote', dst);
}

(function main(){
  if(!fs.existsSync(cfgPath)) return console.error('config not found', cfgPath);
  const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
  ensureDir(themesDir);

  // Preferisci colors.json per le variabili di colore
  if(fs.existsSync(colorsPath)){
    const colors = JSON.parse(fs.readFileSync(colorsPath, 'utf8'));
    if(colors && colors.vars) writeColors(colors.name || 'default', colors.vars);
  } else if(cfg.themes && typeof cfg.themes === 'object'){
  // fallback: costruisci i file tema dal cfg
    for(const name of Object.keys(cfg.themes)) writeColors(name, cfg.themes[name]);
  } else if(cfg.theme && typeof cfg.theme === 'object'){
    writeColors(cfg.theme.name || 'default', cfg.theme);
  } else {
  console.error('nessun dato tema/colori trovato nella config o in colors.json');
  }
})();
