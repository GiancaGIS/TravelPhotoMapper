"""Presentation shared by the embedded journal and standalone HTML albums."""
from datetime import date
from itertools import groupby

from PySide6.QtCore import QDate, QLocale

from travel_photo_mapper.i18n import TRANSLATIONS


def album_sections(photos, language):
    """Keep row numbers aligned with the filtered list and map markers."""
    messages = TRANSLATIONS[language]
    locale = QLocale(language)

    def format_day(day: date, pattern):
        return locale.toString(QDate(day.year, day.month, day.day), pattern)

    def count(n):
        suffix = "one" if n == 1 else "other"
        return messages[f"count.photos.{suffix}"].format(count=n)

    sections, dates = [], []
    start = 0
    for day, group in groupby(photos, lambda p: p.taken_at.date() if p.taken_at else None):
        length = sum(1 for _ in group)
        if day:
            dates.append(day)
            label = format_day(day, "dddd d MMMM yyyy")
            label = label[0].upper() + label[1:]
        else:
            label = messages["date.unknown"]
        sections.append(dict(start=start, title=label, count=count(length)))
        start += length

    period = ""
    if dates:
        first, last = min(dates), max(dates)
        period = format_day(last, "d MMM yyyy")
        if first != last:
            pattern = "d MMM yyyy" if first.year != last.year else "d MMM"
            period = format_day(first, pattern) + " – " + period
    return sections, period


ALBUM_STYLE = r"""
*{box-sizing:border-box}
[hidden]{display:none!important}
:root{
  scrollbar-gutter:stable;color-scheme:light;--bg:#faf9f5;--ink:#172e32;--muted:#52686a;
  --accent:#116960;--line:#d5dfd9;--panel:#e6eee9;--badge:#dcefe9;
}
:root.dark{
  color-scheme:dark;--bg:#111e25;--ink:#f4f8fa;--muted:#bfced2;
  --accent:#89e1d2;--line:#364c56;--panel:#20343e;--badge:#21433f;
}
:root:has(#viewer[open]){overflow:clip}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 "Segoe UI",system-ui,sans-serif}
main{max-width:1520px;margin:auto;padding:clamp(16px,2.4vw,36px) 4% 52px}
button,a,select{font:inherit;color:inherit;cursor:pointer;-webkit-tap-highlight-color:transparent}
button{border:0;background:none;padding:0}
a{text-decoration:none}
:focus-visible{outline:3px solid #e6a623;outline-offset:3px}
.journal{
  position:relative;isolation:isolate;overflow:hidden;border-radius:22px;background:#12484b;
  color:#fff;min-height:clamp(196px,18vw,276px);display:flex;align-items:end;gap:24px;
  justify-content:space-between;padding:clamp(24px,3vw,46px);
}
.journal img,.journal::after{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;z-index:-2}
.journal::after{
  content:"";z-index:-1;
  background:linear-gradient(90deg,#062e32ec,#0b303587 49%,#092b300c 88%),linear-gradient(0deg,#00171f84,transparent 68%);
}
.intro{min-width:0}
.kicker{display:flex;align-items:center;gap:11px;letter-spacing:.21em;text-transform:uppercase;
  font-size:11px;font-weight:700;color:#fff4d6}
.kicker::before{content:"";width:28px;height:3px;border-radius:2px;background:#ffcc4c}
h1,h2{font-family:Georgia,"Times New Roman",serif;font-weight:400;margin:0;line-height:1.12}
h1{font-size:clamp(34px,4.35vw,66px);letter-spacing:-.03em;overflow-wrap:anywhere;margin:10px 0 15px}
.meta,nav{display:flex;align-items:center;flex-wrap:wrap;gap:9px 14px}
.meta{font-weight:500;font-size:14px}
.period:not(:empty)::before{content:"";display:inline-block;width:5px;height:5px;border-radius:50%;
  background:#ffcf56;vertical-align:middle;margin-right:14px}
nav{flex-shrink:0;gap:9px}
nav a,nav select{padding:9px 15px;background:#fffffff5;border-radius:25px;color:#113e40;
  font-size:13px;font-weight:650;border:1px solid #fff;max-width:100%;color-scheme:light}
nav select{width:154px}
nav a:hover,nav select:hover{background:#ffcf56;border-color:#ffcf56}
.section-heading{display:flex;align-items:center;gap:14px;margin:32px 0 17px;scroll-margin-top:18px}
.section-heading::after{content:"";flex:1;height:1px;background:var(--line)}
.section-heading h2{font-size:clamp(22px,2vw,29px)}
.number{display:grid;place-items:center;min-width:36px;height:36px;padding:0 6px;border-radius:50%;
  font-size:13px;font-weight:700;font-variant-numeric:tabular-nums;background:var(--badge);color:var(--accent)}
.quantity{order:1;color:var(--muted);font-size:13px;white-space:nowrap}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(255px,100%),1fr));gap:22px 18px}
.card{min-width:0;display:block;text-align:left;border-radius:14px}
.pic{position:relative;aspect-ratio:3/2;width:100%;overflow:hidden;border-radius:14px;background:var(--panel);
  display:grid;place-items:center;color:var(--muted)}
.pic img{position:absolute;inset:0;width:100%;height:100%;display:block;object-fit:cover}
.card:hover .pic::after,.card.selected .pic::after{
  content:"";position:absolute;inset:0;border:3px solid var(--accent);border-radius:inherit;pointer-events:none
}
.caption{display:flex;align-items:baseline;line-height:18px;gap:10px;font-size:13px;margin:8px 3px 0}
.caption span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:500}
.caption time{white-space:nowrap;margin-left:auto;color:var(--accent);font-weight:600;font-variant-numeric:tabular-nums}
dialog{overscroll-behavior:contain;background:#101d25;color:#f5fbfb;border:1px solid #40565f;
  border-radius:20px;width:min(1800px,96vw);max-width:96vw;max-height:98vh;padding:14px 18px}
dialog::backdrop{background:#02090eed}
.bar{display:flex;align-items:center;justify-content:space-between;gap:14px}
.bar span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bar .filename{flex:1;font-size:14px;font-weight:600}
.bar .position{color:#a1e5d7;white-space:nowrap;font-variant-numeric:tabular-nums}
dialog button{background:#263b47;border:1px solid #516976;border-radius:20px;padding:8px 16px;
  white-space:nowrap;font-size:14px;font-weight:500}
dialog button:hover{background:#355061;border-color:#85e2d3}
#frame{height:max(64px,calc(96vh - 134px));display:grid;grid-template:100% / 100%;place-items:center;
  margin:12px auto;background:#0a1116;border-radius:10px;overflow:hidden}
#frame[aria-busy=true]{cursor:progress}
#frame img{width:100%;height:100%;object-fit:scale-down;min-height:0;min-width:0}
@media(max-width:850px){
  .journal{flex-direction:column;align-items:start;gap:18px}
  .journal::after{background:linear-gradient(90deg,#06272eef,#06272e60)}
  nav{flex-wrap:wrap;max-width:100%}
}
@media(max-width:600px){
  main{padding:12px 14px 32px}
  .journal{border-radius:17px;padding:21px 18px}
  h1{font-size:34px}
  .meta{font-size:13px;gap:6px 9px}
  .period:not(:empty)::before{margin-right:9px}
  .grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:14px 10px}
  .pic{aspect-ratio:4/3;border-radius:10px}
  .caption{font-size:11px;gap:5px;margin:5px 1px 0}
  .section-heading{gap:9px;margin:24px 0 14px}
  .section-heading h2{font-size:20px}
  .number{min-width:30px;height:30px;font-size:12px}
  .quantity{font-size:12px}
  nav select,nav a{font-size:12px;padding:8px 11px}
  nav select{width:126px}
  dialog{padding:12px 8px}
  .bar{gap:6px}
  dialog button{font-size:12px;padding:8px 10px}
}
"""
