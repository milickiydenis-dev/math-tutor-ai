"""Print saved homework to A4 using the installed Windows Chromium renderer."""
from base64 import b64encode
from html import escape
from math import cos, sin, radians
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore

from .installation import WORK, INSTALLED
from .homework import BoardTask, coordinate
from .exercises.contract import Exercise
from .installation import ROOT

PRINT_SLOT = BoundedSemaphore(1)
COPY = {
    "en": ("Math Tutor AI • Homework","Parent answer key","Name","Work space","Answer","Verified solution",
           "Minimum moves","Example route","Record squares in order. Separate two routes with a semicolon.",
           "Start","Goal","Checkpoint","Wall","Shortest paths found by testing each move distance in order."),
    "ru": ("Math Tutor AI • Домашняя работа","Ключ для родителей","Имя","Место для решения","Ответ","Проверенное решение",
           "Минимум ходов","Пример маршрута","Запиши клетки по порядку. Два маршрута раздели точкой с запятой.",
           "Старт","Цель","Остановка","Стена","Кратчайшие пути найдены последовательной проверкой числа ходов."),
    "de": ("Math Tutor AI • Hausaufgaben","Lösungsschlüssel für Eltern","Name","Platz für den Rechenweg","Antwort","Geprüfter Lösungsweg",
           "Minimale Zugzahl","Beispielroute","Notiere die Felder der Reihe nach. Trenne zwei Routen mit einem Semikolon.",
           "Start","Ziel","Zwischenziel","Mauer","Kürzeste Wege wurden durch schrittweises Prüfen der Zugzahlen ermittelt."),
}


def text(value):
    return escape(str(value),quote=True)


def fonts():
    folder=ROOT/"frontend/dist/assets"
    css=[]
    for group,chars in [("latin","U+0000-024F"),("cyrillic","U+0400-052F,U+2116")]:
        asset=next(iter(folder.glob(f"manrope-{group}-wght-normal-*.woff2")),None)
        if asset:
            data=b64encode(asset.read_bytes()).decode()
            css.append(f"@font-face{{font-family:Worksheet;src:url(data:font/woff2;base64,{data});"
                       f"font-weight:100 900;unicode-range:{chars};}}")
    return "".join(css)


def grid(size,cells,coordinates=False):
    items=[]
    for index in range(size*size):
        label=cells.get(index,"")
        location=coordinate(size,index) if coordinates else ""
        items.append(f'<div class="cell {"shade" if (index//size+index%size)%2 else ""}">'
                     f'<small>{text(location)}</small><b>{text(label)}</b></div>')
    return f'<div class="board" style="grid-template-columns:repeat({size},1fr)">{"".join(items)}</div>'


def diagram(task, labels):
    if isinstance(task,BoardTask):
        data=task.board
        cells={i:"×" for i in data["walls"]}
        cells[data["start"]]="S"
        cells[data["targets"][-1]]="★"
        if len(data["targets"])>1:
            cells[data["targets"][0]]="◆"
        legend=" · ".join(f"{symbol} {name}" for symbol,name in zip(("S","★","◆","×"),labels[9:13])
                          if symbol in cells.values())
        return grid(data["n"],cells,True)+f"<p class=legend>{text(legend)}</p><p>{text(labels[8])}</p>"
    render=task.render
    figure=render.get("figure") or {}
    model=render.get("visual") or {}
    kind=figure.get("type")
    if kind=="board":
        return rook_marks(figure)
    if kind=="net":
        positions=[(-1,0),(0,0),(1,0),(2,0),(0,-1),(0,1)]
        parts=[]
        for (c,r),label in zip(positions,figure["labels"]):
            for _ in range(figure["rotation"]):c,r=-r,c
            x,y=203+c*36,72+r*36
            parts.append(f'<rect x="{x}" y="{y}" width="36" height="36"/><text x="{x+18}" y="{y+23}">{text(label)}</text>')
        return svg(parts,218)
    if kind in ("fraction","segment"):
        count,marked=figure["divisions"],figure["marked"]
        parts=[]
        for i in range(count):
            x=40+380*i/count
            if kind=="fraction":
                parts.append(f'<rect x="{x}" y="22" width="{380/count}" height="28" fill="{ "#767676" if i<marked else "none"}"/>')
            else:
                parts.append(f'<line x1="{x}" y1="26" x2="{x}" y2="43"/>')
        if kind=="segment":
            parts+=['<line x1="40" y1="35" x2="420" y2="35"/>','<line x1="420" y1="26" x2="420" y2="43"/>',
                    '<text x="40" y="65">0</text><text x="420" y="65">1</text>',
                    f'<circle cx="{40+380*marked/count}" cy="35" r="6" fill="black"/>']
        return svg(parts,78)
    if kind=="signed":
        low,high=min(0,*figure["points"])-2,max(0,*figure["points"])+2
        parts=['<line x1="36" y1="35" x2="424" y2="35"/>']
        for index,value in enumerate(sorted(set([0,*figure["points"]]))):
            x=36+388*(value-low)/(high-low)
            parts.append(f'<circle cx="{x}" cy="35" r="4" fill="black"/><text x="{x}" y="{18 if index%2 else 59}">{value}</text>')
        return svg(parts,65)
    if kind=="angle":
        def point(d,r):
            return 230+r*cos(radians(d)),140-r*sin(radians(d))
        x,y=point(figure["degrees"],108)
        parts=['<path d="M122 140 A108 108 0 0 1 338 140"/>',
               f'<path d="M338 140 H230 L{x:.2f} {y:.2f}" stroke-width="2.5"/>']
        for d in range(0,181,5):
            x,y=point(d,108)
            a,b=point(d,98 if d%15==0 else 103)
            parts.append(f'<line x1="{x:.2f}" y1="{y:.2f}" x2="{a:.2f}" y2="{b:.2f}"/>')
            if d%15==0:
                x,y=point(d,125)
                parts.append(f'<text x="{x:.2f}" y="{y+4:.2f}">{d}°</text>')
        return svg(parts,148)
    if model.get("kind")=="geometry":
        a,b,triangle=model["values"]
        scale=min(230/a,86/b)
        x,y=110+a*scale,16+b*scale
        shape=f"110,16 110,{y} {x},{y}"+("" if triangle else f" {x},16")
        return svg([f'<polygon points="{shape}"/>',
                    f'<text x="{(x+110)/2}" y="{y+15}">{a}</text>',
                    f'<text x="96" y="{(y+16)/2}">{b}</text>'],y+21)
    return ""


def rook_marks(figure):
    n=figure["size"]
    parts=[]
    w=146/n
    for i in range(n*n):
        r,c=divmod(i,n)
        x,y=150+c*w,6+r*w
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{w}"/>')
        label=chr(65+c)+str(r+1)+(" ●" if i in figure["marks"] else "")
        parts.append(f'<text x="{x+w/2}" y="{y+w/2+4}" font-size="9">{text(label)}</text>')
    return svg(parts,158)


def svg(parts,height):
    return f'<svg viewBox="0 0 460 {height}" preserveAspectRatio="xMinYMid meet">{"".join(parts)}</svg>'


def document(identifier, snapshot, key):
    labels=COPY[snapshot.parameters.language]
    title=labels[1] if key else labels[0]
    sections=[]
    for index,task in enumerate(snapshot.tasks,1):
        figure=diagram(task,labels)
        options=""
        if isinstance(task,Exercise) and task.options:
            options='<p class="options">'+"".join(f"<span>{text(option)}</span>" for option in task.options)+"</p>"
        if key and isinstance(task,BoardTask):
            size=task.board["n"]
            paths=" / ".join(" → ".join(coordinate(size,i) for i in [task.board["start"],*route]) for route in task.paths)
            result=f"<p><b>{text(labels[6])}</b> {len(task.paths[0])} · <b>{text(labels[7])}</b> {text(paths)}</p><p>{text(labels[13])}</p>"
        elif key:
            answer=" / ".join(task.solutions)
            guidance=snapshot.guidance[index-1] if snapshot.guidance else ""
            result=f'<p class="key"><b>{text(labels[4])}</b> {text(answer)}</p>'
            if guidance:
                result+=f"<p>{text(guidance)}</p>"
            result+=f'<p>{text(labels[5])}</p><ol>'
            result+="".join(f"<li>{text(step)}</li>" for step in task.steps)+"</ol>"
        else:
            result=f'<div class="work" aria-label="{text(labels[3])}"><i></i><i></i><i></i></div>'
        sections.append(f'<section><p class="prompt"><strong>{index:02d}</strong><span>{text(task.prompt)}</span></p>'
                        f'{figure}{options}{result}</section>')
    colour="#171717" if snapshot.parameters.monochrome else "#42369a"
    name=f'<p>{text(labels[2])} {text(snapshot.name)}</p>' if snapshot.name else ""
    return f'''<!doctype html><html lang="{snapshot.parameters.language}"><meta charset="utf-8">
<title>{text(title)}</title><style>{fonts()}
@page {{size:A4;margin:16mm 17mm 17mm;
 @bottom-left {{content:"Math Tutor AI  ·  {identifier[:8]}";font:9pt Arial;color:#444}}
 @bottom-right {{content:counter(page) " / " counter(pages);font:9pt Arial;color:#444}}
}}
*{{box-sizing:border-box}} body{{margin:0;color:#171717;font:11pt/1.44 Worksheet,Arial,"Segoe UI Symbol",sans-serif}}
header{{border-bottom:1pt solid {colour};padding-bottom:4mm;margin-bottom:4mm}}
h1{{font-size:21pt;color:{colour};margin:0 0 2mm}} p{{margin:1.5mm 0;overflow-wrap:anywhere}}
section{{break-inside:avoid;padding:3.3mm 0;border-bottom:.45pt solid #999}}
.prompt{{display:flex;gap:4mm;margin:0 0 2mm}} .prompt strong{{flex:0 0 6mm;white-space:nowrap;color:{colour};font-variant-numeric:tabular-nums}}
.prompt span{{min-width:0}}
.options{{display:flex;flex-wrap:wrap;gap:2mm 6mm}} .options span{{border:.5pt solid #999;padding:1mm 2mm}}
.work i{{display:block;height:8mm;border-bottom:.45pt solid #aaa}}
.key{{border-left:2pt solid {colour};padding:1mm 3mm}} ol{{margin:1mm 0}}
.board{{width:63mm;display:grid;border:.5pt solid #555;margin:2mm 0}}
.cell{{aspect-ratio:1;border:.4pt solid #999;position:relative;text-align:center;display:grid;place-items:center}}
.cell small{{position:absolute;top:0;left:.4mm;font-size:5.5pt}} .cell b{{padding-top:2mm}}
.shade{{background:#eee;print-color-adjust:exact}} .legend{{font-size:9pt}}
svg{{display:block;width:113mm;max-height:58mm;margin:1mm 0}}
svg rect,svg path,svg line,svg polygon{{stroke:#292929}} svg path,svg polygon,svg rect:not([fill]){{fill:none}}
svg text{{text-anchor:middle;fill:#181818;font:11px Arial}}
</style><header><h1>{text(title)}</h1>{name}<p>{text(identifier[:8])} · {len(snapshot.tasks)}</p></header>
{"".join(sections)}</html>'''


def browser():
    for root in (os.environ.get("ProgramFiles"),os.environ.get("ProgramFiles(x86)"),os.environ.get("LOCALAPPDATA")):
        if root:
            for part in ("Google/Chrome/Application/chrome.exe","Microsoft/Edge/Application/msedge.exe"):
                path=Path(root)/part
                if path.is_file():
                    return path
    raise OSError("Local Chrome or Edge is required")


def pdf(identifier,snapshot,key=False):
    if not PRINT_SLOT.acquire(timeout=30):
        raise TimeoutError("PDF printer busy")
    try:
        temporary=WORK
        temporary.mkdir(exist_ok=True)
        with TemporaryDirectory(prefix="homework-",dir=temporary) as tmp:
            directory=Path(tmp)
            html=directory/"worksheet.html"
            output=directory/"worksheet.pdf"
            html.write_text(document(identifier,snapshot,key),encoding="utf8")
            env={**os.environ,"TEMP":str(directory),"TMP":str(directory)}
            subprocess.run([str(browser()),"--headless","--disable-gpu","--disable-background-networking",
                "--disable-component-update","--disable-sync","--no-first-run","--no-default-browser-check",
                "--host-resolver-rules=MAP * ~NOTFOUND","--no-pdf-header-footer",
                f"--user-data-dir={directory/'profile'}",f"--print-to-pdf={output}",
                html.as_uri()],cwd=directory,env=env,timeout=45,check=True,
                creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            data=output.read_bytes()
            if not data.startswith(b"%PDF-"):
                raise ValueError("Invalid PDF output")
            return data
    finally:
        PRINT_SLOT.release()
