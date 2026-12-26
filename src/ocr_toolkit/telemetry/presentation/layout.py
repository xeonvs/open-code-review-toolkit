"""Navigation, typography and print layout shared by the four offline views."""

from .markup import ReportMarkup

ICONS = {
    "overview": "M3 19V9h4v10zM10 19V4h4v15zM17 19v-7h4v7z",
    "process": "M12 3 4 6v6q0 6 8 9 8-3 8-9V6zM8 12l3 3 5-6",
    "results": "M9 6h12M9 12h12M9 18h12M2 5l2 2 2-3M2 11l2 2 2-3M2 17l2 2 2-3",
    "technical": "M2 12h5l3-9 4 18 3-9h5",
    "print": "M6 8V3h12v5M6 17H3V8h18v9h-3M6 14h12v7H6zM17 11h1",
}


def icon(key: str) -> str:
    return (
        '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        f'<path d="{ICONS[key]}"/></svg>'
    )


def navigation(ui: ReportMarkup, panels: dict[str, str], span: str, captured: str) -> str:
    links = "".join(f'<a href="#{key}">{icon(key)}{ui.label("nav_" + key)}</a>' for key in panels)
    return (
        '<header><div class="identity"><span class="mark">'
        + icon("process")
        + "</span>"
        + f'<h1>{ui.label("report_name")}</h1></div><div class="dates"><b>{span}</b>'
        + (f"<small>{ui.label('report_time').format(date=captured)}</small>" if captured else "")
        + f'</div><button hidden id="print">{icon("print")}{ui.label("report_print")}</button></header>'
        + f'<nav aria-label="{ui.label("report_navigation")}">{links}</nav>'
    )


SCRIPT = """
(() => {
  const links = [...document.querySelectorAll('nav a')];
  const views = [...document.querySelectorAll('main > section')];
  function navigate() {
    const target = document.getElementById(location.hash.slice(1).split('?')[0]);
    const view = target?.closest('main > section') || views[0];
    for (const section of views) section.hidden = section !== view;
    for (const link of links) {
      if (link.hash.slice(1) === view.id) link.setAttribute('aria-current','page');
      else link.removeAttribute('aria-current');
    }
    if (target && target !== view && view.contains(target)) {
      for (let el=target; el; el=el.parentElement) if (el.tagName==='DETAILS') el.open=true;
      target.scrollIntoView();
    } else window.scrollTo(0,0);
  }
  window.addEventListener('hashchange', navigate);
  navigate();
  const print = document.getElementById('print');
  print.hidden=false;
  print.addEventListener('click', () => window.print());
})();
"""

STYLE = """
:root{--ink:#17243a;--muted:#58677b;--line:#dce4ee;--fill:#f1f5fb;--accent:#2256b8;
--good:#007362;--warn:#985500;--bad:#b42336}
body{background:#f5f7fa;font-size:15px;line-height:1.45;font-variant-numeric:tabular-nums}
[hidden]{display:none!important}
main{max-width:1320px;padding:0 clamp(16px,4vw,48px) 2rem;overflow-wrap:anywhere}
header,nav,nav a,.identity,.mark,#print{display:flex;align-items:center}
header{gap:20px;padding:24px 0}.identity{gap:12px}
.mark{width:38px;height:38px;border-radius:12px;background:var(--accent);color:white;justify-content:center}
.mark svg{width:26px;height:26px}
h1{font-size:1.46rem;letter-spacing:-.04em}
.dates{padding-left:20px;border-left:1px solid #cbd6e3;font-size:.88rem}
small{display:block;color:var(--muted);font-size:.8rem}
button,select{font:inherit;color:inherit;cursor:pointer}
a{text-underline-offset:.2em}
:focus-visible{outline:3px solid #2256b8;outline-offset:3px}
#print{margin-left:auto;background:white;border:1px solid var(--line);border-radius:8px;
gap:8px;padding:9px 14px;font-weight:600;font-size:.87rem}
nav{background:#f5f7fa;gap:clamp(16px,3vw,42px);margin:0 0 20px;padding:0;border-bottom:1px solid #ccd7e4}
nav a{color:var(--muted);padding:13px 0;gap:8px;text-decoration:none;font-weight:600;border-bottom:3px solid transparent}
nav a[aria-current],nav a:hover{color:var(--accent);border-color:currentColor}
main>section{margin:0;padding:0;border:0;border-radius:0;background:transparent;min-width:0}
main>section>h2{font-size:1.65rem;letter-spacing:-.03em}
.panel,section>details{background:#fff;border:1px solid var(--line);border-radius:16px;
padding:clamp(16px,2vw,26px);min-width:0;margin:0 0 16px}
section>details{padding:16px 21px}
section h3,.panel h3{margin:0 0 12px;line-height:1.3;font-size:1.13rem;letter-spacing:-.02em}
section .muted,footer{font-size:.88rem;line-height:1.5}
.duo{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:16px;align-items:start}
.duo>*{min-width:0}
section .lead{padding:clamp(18px,2.4vw,32px);border-top:4px solid var(--accent)}
.eyebrow{font-size:.74rem;letter-spacing:.11em;text-transform:uppercase;font-weight:750;color:var(--accent)}
.brief:has(.summary-bars){display:grid;grid-template-columns:1.55fr 1fr;gap:32px;align-items:center}
.summary-bars{background:#f5f8fc;border-radius:12px;padding:16px 21px;font-size:.92rem}
.summary-rate{display:flex;justify-content:space-between;margin:9px 0 5px}
.summary-bars .rail:first-of-type i{background:#667d98}
.print-only{display:none}
.brief h2{margin:8px 0 10px;font-size:clamp(1.5rem,2.1vw,2rem);line-height:1.2;letter-spacing:-.035em;text-wrap:balance}
.brief p{margin:0;color:var(--muted);max-width:100ch}
.highlights{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));
margin:22px 0 0;border-top:1px solid var(--line);padding-top:20px}
.highlights div{padding:0 20px;border-left:1px solid var(--line)}
.highlights div:first-child{padding-left:0;border:0}.highlights div:last-child{padding-right:0}
.highlights dt{font-weight:600;font-size:.92rem}.highlights dd{margin:0;color:var(--muted);font-size:.83rem}
.highlights dd:first-of-type{color:var(--ink);font-size:clamp(1.85rem,2.7vw,2.6rem);font-weight:680;letter-spacing:-.045em;margin:4px 0}
.fact,.reach,.pair{font-size:.91rem;display:grid;align-items:center;gap:16px}
.fact{grid-template-columns:minmax(0,1fr) auto;padding:10px 0;border-bottom:1px solid var(--line)}
.fact b,.reach b{font-weight:650;white-space:nowrap}.focus .fact b{font-size:1.2rem}
.reach{grid-template-columns:minmax(0,1fr) minmax(0,1.3fr) 5rem;margin:10px 0}
.reach b{text-align:right}
.rail{display:block;background:#e6edf7;height:9px;border-radius:6px;position:relative}
.rail i{display:block;background:var(--accent);height:100%;border-radius:6px}
.jump{display:inline-block;text-decoration:none;font-weight:650;font-size:.91rem;margin-top:16px}
.jump:hover{text-decoration:underline}
.pair{grid-template-columns:1fr 1.4fr 1fr;padding:12px 0;border-bottom:1px solid var(--line)}
.pair>:last-child{text-align:right}.captions{color:var(--muted);font-size:.82rem}
.paired{display:grid;grid-template-columns:4em 1fr 4em;align-items:center;gap:10px}
.paired b{color:var(--accent);text-align:right}
.paired .rail{height:4px}.paired .rail>*{position:absolute}
.paired .rail em,.paired .rail strong{width:14px;height:14px;border:2px solid var(--muted);
background:white;border-radius:50%;transform:translate(-50%,-50%);top:50%}
.paired .rail strong{background:var(--accent);border-color:var(--accent);width:10px;height:10px}
.spend figure{border:0;padding:0}.spend .series{color:var(--ink)}.spend .legend{display:none}
.table-wrap{max-width:100%}.table-wrap td,.table-wrap th{min-width:6em}
section[id],section [id]{scroll-margin-top:var(--nav-height,7rem)}
@media(max-width:980px){
 .brief:has(.summary-bars){grid-template-columns:1fr;gap:15px}
 .highlights{grid-template-columns:1fr 1fr;gap:16px}
 .highlights div:nth-child(odd){padding-left:0;border:0}
 .duo{grid-template-columns:minmax(0,1fr)}
 nav{gap:16px;font-size:.87rem}
}
@media(max-width:720px){
 header{padding:15px 0;flex-wrap:wrap;gap:10px}.dates{order:3;flex:0 0 100%;padding:0;border:0}
 #print{font-size:.76rem;padding:6px 9px}.identity{gap:8px}h1{font-size:1.18rem}
 nav{display:grid;grid-template-columns:1fr 1fr;gap:0 8px;padding:4px 0;margin-bottom:12px}
 nav a{padding:8px 0;gap:5px;font-size:.8rem}nav svg{width:16px;flex-shrink:0}
 .pair{display:flex;flex-direction:column;align-items:stretch;gap:8px}
 .pair>:last-child{text-align:left}.pair:not(.captions)>:last-child:before{content:attr(data-caption);display:block;color:var(--muted)}
 .captions b:last-child{display:none}
 .highlights{gap:14px 8px}.highlights div{padding:0 0 0 10px}
 .highlights dt,.highlights dd{font-size:.8rem}.highlights dd:first-of-type{font-size:1.63rem}
 .reach{grid-template-columns:1fr .8fr auto;font-size:.8rem;gap:9px}
 .fact{font-size:.84rem;gap:8px}.distribution{grid-template-columns:minmax(0,1fr) minmax(0,1fr) auto;gap:8px}
 .num-grid{grid-template-columns:1fr}
}
@media print{
 @page{size:A4;margin:12mm}
 body{background:white;font-size:10pt}main{padding:0}
 nav,#print,.jump,details:not([open]),footer,output{display:none!important}
 header{padding:0 0 12px}.panel,.lead{break-inside:avoid;padding:12px!important;margin-bottom:10px}
 .duo{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
 .highlights{grid-template-columns:repeat(2,1fr);padding-top:8px;margin-top:8px}
 .highlights dd:first-of-type{font-size:17pt}.brief h2{font-size:15pt}
 .fact,.reach,.pair,section .muted,small{font-size:9pt}.pair{display:grid;gap:6px}
 .reach{grid-template-columns:1.55fr 1fr auto;gap:8px}
 .pair{break-inside:avoid}.print-only{display:block}
 .ops .panel,.quality-panel{break-inside:auto}
 figure,.rating-row{break-inside:avoid}
 .table-wrap{overflow:visible}.table-wrap table{table-layout:fixed}
 .table-wrap td,.table-wrap th{min-width:0;white-space:normal;overflow-wrap:anywhere;padding:.25rem}
 .rail,.rail i,.mark,.segments,svg{print-color-adjust:exact}
}
"""
