"""Static, network-independent report interactions. Provider values stay in escaped markup."""

STYLE = """
nav{position:sticky;top:0;z-index:2;background:#f2f6fa;padding:.7rem 0}
section[id],h3[id]{scroll-margin-top:var(--nav-height,4rem)}.trend svg{width:100%;height:9rem;overflow:visible;
background:repeating-linear-gradient(to top,#dde6ec 0 1px,transparent 1px 25%)}
.series{fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;vector-effect:non-scaling-stroke}
.series.s1{stroke-dasharray:8 4}.series.s2{stroke-dasharray:2 6}.series.s3{stroke-dasharray:6 3 2 3}
.s0{color:#195d94}.s1{color:#b45517}.s2{color:#307353}.s3{color:#526175}
.legend{font-size:.9rem}.partial-period{fill:#dde8f0;opacity:.65}
.trend-ticks{position:relative;height:1.55rem;margin-inline:1rem;font-size:.68rem}
.trend-ticks time{position:absolute;transform:translateX(-50%);white-space:nowrap}
.segments{display:flex;height:1.3rem;overflow:hidden;border-radius:.3rem;background:var(--fill)}
.segment{display:grid;place-items:center;min-width:0;color:white;font-size:.73rem;line-height:1}
.tone-0{--segment:#145791}.tone-1{--segment:#237258}.tone-2{--segment:#9c3845}
.tone-3{--segment:#8e5016}.tone-4{--segment:#5a4789}.tone-5{--segment:#476475}
.tone-6{--segment:#685b20}.tone-7{--segment:#76476b}
.segment{background:var(--segment)}svg .plot-mark{fill:var(--segment)}
.dot-strip{display:block;width:100%;height:3rem;background:var(--fill);border-radius:.3rem}
.dot-strip .plot-mark{opacity:.75}.dot-marker{stroke:var(--ink);stroke-dasharray:3 2}
.plot-axis{display:flex;justify-content:space-between;gap:.45rem;flex-wrap:wrap;font-size:.81rem}
@media(max-width:1100px){.trend-ticks .extra-tick{visibility:hidden}}
@media(max-width:560px){.trend-ticks .mobile-extra-tick{visibility:hidden}}
output{display:block;background:#edf4fa;padding:.4rem}output[hidden]{display:none}
thead button{font:inherit;font-weight:600;text-align:left;color:inherit;background:none;border:0;cursor:pointer}
th[aria-sort=ascending] button::after{content:" ↑"}th[aria-sort=descending] button::after{content:" ↓"}
"""

SCRIPT = """
const nav = document.querySelector('nav');
if (nav) new ResizeObserver(() => document.documentElement.style.setProperty(
  '--nav-height', (nav.offsetHeight + 8) + 'px'
)).observe(nav);
for (const chart of document.querySelectorAll('.trend')) {
  const svg = chart.querySelector('svg'), out = chart.querySelector('output');
  const [dates, series] = JSON.parse(chart.dataset.points);
  const labels = [...chart.querySelectorAll('.legend span')].map(s => s.textContent);
  const units = JSON.parse(chart.querySelector('.legend').dataset.units);
  function formatted(value, field) {
    if (value == null) return '—';
    const lang = document.documentElement.lang;
    if (field === 'usd') return (value > 0 && value < .01 ? '< $' : '$') +
      (value > 0 && value < .01 ? .01 : value).toLocaleString(lang,
      {minimumFractionDigits: 2, maximumFractionDigits: 2});
    if (field === 'seconds') {
      const [unit, scale] = value >= 86400 ? ['day',86400] : value >= 3600 ?
        ['hour',3600] : value >= 60 ? ['minute',60] : ['second',1];
      return (value/scale).toLocaleString(lang,{style:'unit',unit,maximumFractionDigits:2});
    }
    return value.toLocaleString(lang,{maximumFractionDigits:2});
  }
  let index = 0;
  function show(i) {
    index = Math.max(0, Math.min(dates.length - 1, i));
    out.hidden = false;
    out.textContent = [dates[index], ...series.map((s,k) => labels[k] + ' ' +
      formatted(s[index], units[k]))].join(' · ');
  }
  svg.addEventListener('pointermove', e => {
    const point = new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse());
    show(Math.round(point.x/svg.dataset.plotWidth*(dates.length-1)));
  });
  svg.addEventListener('focus', () => show(index));
  svg.addEventListener('pointerleave', () => { if (document.activeElement !== svg) out.hidden = true; });
  svg.addEventListener('blur', () => {out.hidden = true;});
  svg.addEventListener('keydown', e => {
    if (e.key === 'Escape') out.hidden = true;
    if (['ArrowLeft','ArrowRight','Home','End'].includes(e.key)) {
      e.preventDefault();
      show(e.key === 'Home' ? 0 : e.key === 'End' ? dates.length-1 : index+(e.key === 'ArrowRight'?1:-1));
    }
  });
}
for (const table of document.querySelectorAll('table')) {
  if (!table.tHead || !table.tBodies.length) continue;
  const compare = new Intl.Collator(document.documentElement.lang, {numeric:true});
  [...table.tHead.rows[0].cells].forEach((th,i) => {
    const button = document.createElement('button');
    button.type = 'button'; button.textContent = th.textContent; th.replaceChildren(button);
    button.onclick = () => {
      const asc = th.getAttribute('aria-sort') !== 'ascending';
      for (const cell of th.parentNode.cells) cell.removeAttribute('aria-sort');
      th.setAttribute('aria-sort', asc?'ascending':'descending');
      const body = table.tBodies[0];
      const value = row => row.cells[i].querySelector('[data-sort]')?.dataset.sort ?? row.cells[i].textContent.replace(/[\\u202f\\u00a0]/g,'');
      const number = s => /^-?[0-9]+(?:\\.[0-9]+)?(?:e[+-]?[0-9]+)?(?:%.*)?$/i.test(s) ? parseFloat(s) : NaN;
      const rows = [...body.rows].sort((a,b) => {
        const x=value(a), y=value(b), diff=number(x)-number(y);
        if ((x === '—') !== (y === '—')) return x === '—' ? 1 : -1;
        return (asc?1:-1)*(Number.isNaN(diff)?compare.compare(x,y):diff);
      });
      for (const row of rows) body.appendChild(row);
      table.dispatchEvent(new Event('ocr-sorted', {bubbles:true}));
    };
  });
}
"""

STYLE += """
.distribution{display:grid;grid-template-columns:minmax(8rem,1fr) 2fr auto;align-items:center;gap:1rem;margin:.45rem 0}
.distribution svg{width:100%;height:.7rem;background:#eef3f6}.distribution rect{fill:#286895}
.distribution>:first-child{min-width:0;overflow-wrap:anywhere}
.report-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:1rem}
section h3{margin-top:1.7rem}.legend span{font-weight:600}
"""

STYLE += """
.activity-grid{max-width:100%;overflow-x:auto;padding:6px}.activity-grid svg{display:block}
.activity-grid text{font:10px system-ui;fill:#46586c}.activity-grid rect:focus{outline:2px solid #162c3c}
.level0{fill:#e5eaf0}.level1{fill:#c8defa}.level2{fill:#86b4ef}.level3{fill:#427bc9}.level4{fill:#16478d}
"""

SCRIPT += """
for(const grid of document.querySelectorAll('.activity-grid')) {
  const days = [...grid.querySelectorAll('rect')], out = grid.nextElementSibling;
  function show(day){out.textContent = day.getAttribute('aria-label'); out.hidden = false;}
  grid.addEventListener('pointerover', e => {if(e.target.matches('rect')) show(e.target);});
  grid.addEventListener('pointerleave', () => {
    if(days.includes(document.activeElement)) show(document.activeElement); else out.hidden = true;
  });
  grid.addEventListener('focusin', e => {if(e.target.matches('rect')) show(e.target);});
  grid.addEventListener('focusout', () => {out.hidden = true;});
  grid.addEventListener('keydown', e => {
    if(e.key === 'Escape') out.hidden = true;
    const index = days.indexOf(e.target), delta = {ArrowRight:7, ArrowLeft:-7, ArrowUp:-1, ArrowDown:1}[e.key];
    if(index < 0 || delta === undefined) return;
    e.preventDefault();
    const next=days[index+delta];
    if(!next) return;
    e.target.tabIndex=-1;next.tabIndex=0;next.focus();
  });
}
"""
