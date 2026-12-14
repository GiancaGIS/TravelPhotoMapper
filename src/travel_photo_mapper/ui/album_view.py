"""Local HTML reader. The page sees filtered row numbers, never filesystem paths."""
from __future__ import annotations

import json

from PySide6.QtCore import QObject, QThreadPool, Qt, Signal, Slot
from PySide6.QtWebEngineWidgets import QWebEngineView

from travel_photo_mapper.album_layout import ALBUM_STYLE, album_sections
from travel_photo_mapper.i18n import get_language, tr, trn
from travel_photo_mapper.services.thumbnail_worker import ThumbnailWorker
from travel_photo_mapper.ui.web_channel import attach_channel


class AlbumBridge(QObject):
    selected = Signal(int)
    original = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.revision = 0
        self.indices = []
        self.paths = []
        self.data = None
        self.grid = QThreadPool(self)
        self.grid.setMaxThreadCount(3)
        self.viewer = QThreadPool(self)
        self.viewer.setMaxThreadCount(2)
        self.active = set()
        self.pending = {}
        self.current = None
        self.large_jobs = set()
        self.large_pending = {}
        self.cover_pool = QThreadPool(self)
        self.cover_pool.setMaxThreadCount(1)

    def reset(self):
        self.revision += 1
        self.pending.clear()
        self.current = None
        self.large_pending.clear()
        self.cover_pool.clear()
        self.indices = []
        self.paths = []
        self.data = None

    @Slot(result="QVariant")
    def initial(self):
        return self.data

    @Slot(int)
    def loadCover(self, revision):
        if revision != self.revision or not self.paths:
            return
        row = self.data["cover"]
        worker = ThumbnailWorker(revision, row, self.paths[row], (1920, 1280), data_uri=True)
        worker.signals.finished.connect(self._cover_ready)
        self.cover_pool.start(worker)

    @Slot(int, int, object)
    def _cover_ready(self, revision, row, data):
        if revision == self.revision and data:
            self.parent().page().runJavaScript(f"window.receiveCover?.({revision}, {json.dumps(data)})")

    @Slot(int, int, bool)
    def visible(self, revision, row, visible):
        if revision != self.revision or not 0 <= row < len(self.paths):
            return
        if not visible:
            self.pending.pop(row, None)
        elif (revision, row) not in self.active:
            self.pending[row] = self.paths[row]
            self._schedule()

    def _schedule(self):
        while self.pending and len(self.active) < self.grid.maxThreadCount():
            row = next(iter(self.pending))
            path = self.pending.pop(row)
            self.active.add((self.revision, row))
            worker = ThumbnailWorker(self.revision, row, path, (720, 600), data_uri=True)
            worker.signals.finished.connect(self._thumbnail)
            self.grid.start(worker)

    @Slot(int, int, object)
    def _thumbnail(self, revision, row, data):
        self.active.discard((revision, row))
        if revision == self.revision:
            self.parent().deliver_image(revision, row, False, data)
        self._schedule()

    @Slot(int, int)
    def open(self, revision, row):
        if revision != self.revision or not 0 <= row < len(self.paths):
            return
        self.current = row
        for other in list(self.large_pending):
            if (other - row) % len(self.paths) not in (0, 1, len(self.paths)-1):
                del self.large_pending[other]
        self.selected.emit(self.indices[row])

    @Slot(int, int)
    def openOriginal(self, revision, row):
        if revision == self.revision and row == self.current:
            self.selected.emit(self.indices[row])
            self.original.emit()

    @Slot(int, int, int)
    def requestImage(self, revision, row, edge):
        if revision != self.revision or not 0 <= row < len(self.paths):
            return
        if (revision, row) not in self.large_jobs:
            self.large_pending[row] = max(2048, min(3840, edge))
            self._schedule_large()

    def _schedule_large(self):
        while self.large_pending and len(self.large_jobs) < self.viewer.maxThreadCount():
            row = self.current if self.current in self.large_pending else next(iter(self.large_pending))
            edge = self.large_pending.pop(row)
            self.large_jobs.add((self.revision, row))
            worker = ThumbnailWorker(self.revision, row, self.paths[row], (edge, edge), data_uri=True)
            worker.signals.finished.connect(self._large)
            self.viewer.start(worker)

    @Slot(int, int, object)
    def _large(self, revision, row, data):
        self.large_jobs.discard((revision, row))
        if revision == self.revision:
            self.parent().deliver_image(revision, row, True, data)
        self._schedule_large()


class AlbumView(QWebEngineView):
    def __init__(self, parent):
        super().__init__(parent)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setAcceptDrops(False)
        self.bridge = AlbumBridge(self)
        self.channel = attach_channel(self.page(), self.bridge, "album", PAGE)

    def display(self, title, photos, indices, dark, cover_row=0):
        bridge = self.bridge
        bridge.reset()
        bridge.indices = list(indices)
        bridge.paths = [photos[i].path for i in indices]
        entries = []
        for i in indices:
            photo = photos[i]
            stamp = photo.taken_at
            entries.append([photo.filename, stamp.strftime("%d/%m/%Y") if stamp else tr("date.unknown"),
                            stamp.strftime("%H:%M") if stamp else ""])
        sections, period = album_sections((photos[i] for i in indices), get_language())
        bridge.data = {
            "sections": sections, "period": period, "jump": tr("album.page.jump"),
            "cover": cover_row if 0 <= cover_row < len(entries) else 0,
            "revision": bridge.revision, "title": title, "photos": entries,
            "count": trn("count.photos", len(entries)), "lang": get_language(), "dark": dark,
            "journal": tr("album.page.eyebrow"), "empty": tr("v2.none"),
            "missing": tr("details.preview_unavailable"), "close": tr("common.close"),
            "original": tr("viewer.original"), "prev": tr("album.page.previous"), "next": tr("album.page.next"),
        }
        self.page().runJavaScript(f"window.showAlbum?.({json.dumps(bridge.data)})")

    def deliver_image(self, revision, row, large, data):
        args = json.dumps([revision, row, large, data])
        self.page().runJavaScript(f"window.receiveImage?.(...{args})")

    def follow_viewer(self, index):
        if index in self.bridge.indices:
            row = self.bridge.indices.index(index)
            self.page().runJavaScript(f"if (window.openPhoto && viewer.open) openPhoto({row})")

    def set_dark(self, dark):
        if self.bridge.data:
            self.bridge.data["dark"] = dark
        self.page().runJavaScript(f"window.theme?.({json.dumps(dark)})")


PAGE = r"""<!doctype html>
<html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src qrc: 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>""" + ALBUM_STYLE + r"""</style></head>
<body><main>
<header class="journal">
  <img id="cover" alt="" hidden>
  <div class="intro"><div class="kicker"></div><h1></h1>
    <div class="meta"><span id="count"></span><span class="period"></span></div>
  </div>
  <nav><select id="jump" hidden></select></nav>
</header>
<div id="pages"></div></main>
<dialog id="viewer" aria-labelledby="caption">
  <div class="bar"><span id="caption" class="filename"></span><button id="original"></button><button id="close"></button></div>
  <div id="frame"></div>
  <div class="bar"><button id="prev"></button><span id="position" class="position"></span><button id="next"></button></div>
</dialog>
<script>/* QT_WEB_CHANNEL */</script><script>
'use strict';
const $=s=>document.querySelector(s), viewer=$('#viewer'), frame=$('#frame');
function node(tag,text,cls){
 const el=document.createElement(tag);el.textContent=text;if(cls)el.className=cls;return el;
}
let api, state, observer, current, tiles=[];
const inView=new Set(), recent=new Map(), decoding=new Set();
const RECENT_LIMIT=24;
function retain(row,img){
 recent.set(row,img);
 if(recent.size>RECENT_LIMIT)recent.delete(recent.keys().next().value);
}
async function receiveTile(revision,row,url){
 if(!inView.has(row)||decoding.has(row))return;
 decoding.add(row);
 let img=null;
 if(url){
   img=new Image();
   img.alt=state.photos[row][0];
   img.src=url;
   try{await img.decode()}catch{img=null}
 }
 if(revision!==state.revision)return;
 decoding.delete(row);
 if(!inView.has(row)){
   if(img)retain(row,img);
   return;
 }
 tiles[row].replaceChildren(img || node('span',state.missing));
}
function updateTiles(entries){
 const incoming=[];
 for(const entry of entries){
   const tile=entry.target, row=Number(tile.dataset.row);
   if(entry.isIntersecting){
     inView.add(row);
     if(recent.has(row)){
       tile.replaceChildren(recent.get(row));
       recent.delete(row);
     }else if(!decoding.has(row) && !tile.firstChild){
       incoming.push(entry);
     }
   }else if(inView.delete(row)){
     const image=tile.querySelector('img');
     if(image)retain(row,image);
     else if(!decoding.has(row))api.visible(state.revision,row,false);
     tile.replaceChildren();
   }
 }
 // Fill the viewport before fetching thumbnails above and below it.
 const distance=e=>Math.abs(e.boundingClientRect.top+e.boundingClientRect.height/2-innerHeight/2);
 incoming.sort((a,b)=>distance(a)-distance(b));
 for(const entry of incoming)api.visible(state.revision,Number(entry.target.dataset.row),true);
}
function theme(dark){document.documentElement.classList.toggle('dark',dark)}
const decoded=new Map(), requested=new Set();
let loadTimer, near=new Set();
function request(i){
 if(decoded.has(i)||requested.has(i))return;
 requested.add(i);
 const edge=Math.max(frame.clientWidth,frame.clientHeight)*devicePixelRatio;
 api.requestImage(state.revision,i,edge<=2048?2048:edge<=3000?3072:3840);
}
function present(){
 if(!viewer.open || !decoded.has(current))return;
 const image=decoded.get(current);
 const [name,date,time]=state.photos[current];
 $('#caption').textContent=[name,date,time].filter(Boolean).join(' · ');
 $('#position').textContent=(current+1)+' / '+tiles.length;
 frame.replaceChildren(image || node('span',state.missing));
 frame.setAttribute('aria-busy','false');
 for(const i of near)request(i);
}
async function receiveLarge(revision,row,url){
 if(!viewer.open||!near.has(row)){requested.delete(row);return}
 let img=new Image();
 img.alt=state.photos[row][0];
 img.src=url;
 try{await img.decode()}catch{img=null}
 if(state.revision!==revision)return;
 requested.delete(row);
 if(!viewer.open||!near.has(row))return;
 decoded.set(row,img);
 if(row===current)present();
}
function openPhoto(i){
 const n=state.photos.length;
 current=(i+n)%n;
 near=new Set([current,(current+1)%n,(current+n-1)%n]);
 for(const index of decoded.keys())if(!near.has(index))decoded.delete(index);
 for(const index of requested)if(!near.has(index))requested.delete(index);

 if(!viewer.open)viewer.showModal();
 api.open(state.revision,current);
 clearTimeout(loadTimer);
 if(decoded.has(current)){present();return}
 frame.setAttribute('aria-busy','true');
 if(!frame.querySelector('img')){
   $('#caption').textContent=state.photos[current][0];
   $('#position').textContent=(current+1)+' / '+tiles.length;
   frame.replaceChildren(node('span','…'));
 }
 loadTimer=setTimeout(()=>request(current),35);
}
const jump=$('#jump');
jump.onchange=()=>{
 const section=document.getElementById(jump.value);
 if(section)section.scrollIntoView();
 jump.selectedIndex=0;
};
async function receiveCover(revision,url){
 if(state?.revision!==revision)return;
 const cover=$('#cover');
 cover.src=url;
 try{await cover.decode()}catch{return}
 if(state.revision===revision)cover.hidden=false;
}
function showAlbum(data){
 if(!data || (state && data.revision<=state.revision))return;
 if(viewer.open)viewer.close();
 clearTimeout(loadTimer);decoded.clear();requested.clear();near.clear();
 observer?.disconnect();tiles=[];inView.clear();recent.clear();decoding.clear();state=data;theme(data.dark);
 document.documentElement.lang=data.lang;
 $('#cover').hidden=true;$('#cover').removeAttribute('src');
 $('.period').textContent=data.period;
 jump.setAttribute('aria-label',data.jump);
 jump.replaceChildren(new Option(data.jump,''));
 jump.hidden=data.sections.length<2;
 $('.kicker').textContent=data.journal;$('h1').textContent=data.title;
 $('#count').textContent=data.count;$('#close').textContent=data.close+'  ×';
 $('#original').textContent=data.original;
 $('#prev').textContent='←  '+data.prev;$('#next').textContent=data.next+'  →';
 const pages=$('#pages');pages.replaceChildren();window.scrollTo(0,0);
 if(!data.photos.length){pages.append(node('h2',data.empty));return}
 observer=new IntersectionObserver(entries=>{
   if(state===data)updateTiles(entries);
 },{rootMargin:'680px 0px'});
 api.loadCover(data.revision);
 let sectionIndex=0,grid;
 const fragment=document.createDocumentFragment();
 data.photos.forEach(([name,day,time],i)=>{
   const section=data.sections[sectionIndex];
   if(section && i===section.start){
     sectionIndex++;
     const heading=node('div','','section-heading');
     heading.id='day-'+sectionIndex;
     heading.append(node('span',String(sectionIndex).padStart(2,'0'),'number'),
                    node('h2',section.title),node('span',section.count,'quantity'));
     jump.add(new Option(section.title,heading.id));
     grid=node('div','','grid');fragment.append(heading,grid);
   }
   const card=node('button','','card'),pic=node('div','','pic'),cap=node('div','','caption');
   cap.append(node('span',name),node('time',time));pic.dataset.row=i;
   card.title=name;card.append(pic,cap);card.onclick=()=>openPhoto(i);grid.append(card);
   tiles.push(pic);observer.observe(pic);
 });
 pages.append(fragment);
}
$('#original').onclick=()=>api.openOriginal(state.revision,current);
$('#close').onclick=()=>viewer.close();
$('#prev').onclick=()=>openPhoto(current-1);
$('#next').onclick=()=>openPhoto(current+1);
viewer.onkeydown=e=>{
 if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();openPhoto(current+(e.key==='ArrowRight'?1:-1))}
};
viewer.onclose=()=>{
 if(viewer.open)return;
 clearTimeout(loadTimer);decoded.clear();near.clear();frame.replaceChildren();
};
new QWebChannel(qt.webChannelTransport,channel=>{
 api=channel.objects.album;
 window.receiveImage=(revision,row,large,url)=>{
   if(!state||revision!==state.revision)return;
   if(large)return receiveLarge(revision,row,url);
   return receiveTile(revision,row,url);
 };
 api.initial(showAlbum);
});
</script></body></html>"""
