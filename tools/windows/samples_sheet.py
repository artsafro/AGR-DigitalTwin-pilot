"""new-case: Russian window sample cards with paired native daylight views (#2288)."""
from pathlib import Path
import os

from PIL import Image, ImageDraw, ImageFont


def font(size):
    win = Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/'segoeui.ttf'
    return ImageFont.truetype(str(win) if win.is_file() else 'DejaVuSans.ttf',size)


def _section(draw,x,y,lines,window,scale,marked):
    a,b,c,d=window
    draw.rectangle((x,y,x+584,y+215),fill='white',outline='#dbe0e4')
    def pt(u,v):
        return (x+14+(max(a,min(b,u))-a)*scale, y+10+(d-max(c,min(d,v)))*scale)
    for key,segments in lines.items():
        tone='#1c3c47' if 'frame' in key.lower() else '#708089'
        if key.endswith(('bottom','junction')):
            tone='#9c592b'
        for s,t in segments:
            if max(s[0],t[0])<a or min(s[0],t[0])>b or max(s[1],t[1])<c or min(s[1],t[1])>d:
                continue
            # Clip at the crop, rather than bending the polyline at its border.
            lo,hi=0,1
            for p,q,m,n in zip(s,t,(a,c),(b,d),strict=True):
                if p!=q:
                    land=sorted(((m-p)/(q-p),(n-p)/(q-p)))
                    lo,hi=max(lo,land[0]),min(hi,land[1])
            if lo<=hi:
                point=lambda f: pt(*(p+(q-p)*f for p,q in zip(s,t,strict=True)))
                draw.line((point(lo),point(hi)),fill=tone,width=2)
    u=pt(0,0)
    if marked:
        draw.ellipse((u[0]-14,u[1]-14,u[0]+14,u[1]+14),outline='#bb2d36',width=3)
    z=y+195
    draw.line((x+15,z,x+15+.1*scale,z),fill='#294452',width=3)
    draw.text((x+21+.1*scale,z-12),'100 мм',font=font(15),fill='#294452')


def choice_label(choice):
    """Explain the recorded route without guessing catalogue availability for old receipts."""
    if asset := choice.get('asset'):
        return asset
    checked = choice.get('catalogue_checked')
    if checked is True:
        return 'сгенерирован · подходящего каталожного типа нет'
    if checked is False:
        return 'сгенерирован · каталог не подключён'
    return 'сгенерирован · нет сведений о проверке каталога'


def sheets(stage, samples, *, revision=False):
    if not samples:
        raise ValueError('no sample pairs for sheet')
    names=[]
    big,normal,small=map(font,(27,19,16))
    for s in samples:
        tid,row=s['id'],s['row']
        page=Image.new('RGB',(1232,886),'#edf2f4')
        draw=ImageDraw.Draw(page)
        ink='#1b3440'
        draw.text((18,10),'Нижнее примыкание · ревизия одного образца' if revision else
                  'Окна · образец для согласования',font=big,fill=ink)
        mode=choice_label(s['choice'])
        draw.text((18,51),f"{tid}   {row['width_m']*1000:.0f} × {row['height_m']*1000:.0f} мм   ·   "
                  f"{len(s['member_names'])} проёмов   ·   {mode}",font=normal,fill=ink)
        for x,kind,label in [(18,'source','Исходник'),(630,'revised' if revision else 'sample','Образец в проёме')]:
            draw.text((x,87),label,font=big,fill=ink)
            path=stage/f'{tid}-{kind}.png'
            with Image.open(path) as pic:
                page.paste(pic.convert('RGB').resize((584,365),Image.Resampling.LANCZOS),(x,126))
        gap=s['gaps_mm']; gap_text=' / '.join(f'{gap[k]:.1f}' for k in ('left','right','bottom','top'))
        draw.text((18,507),f"Зазоры слева / справа / снизу / сверху: {gap_text} мм.  Минус — нахлёст.",font=normal,fill=ink)
        draw.text((18,535),f"Лицевая плоскость рамы: {row['front_setback_m']*1000:.1f} мм от фасада;  "
                  f"глубина сборки: {s['native']['frame_depth_mm']:.1f} мм;  "
                  f"от торца откоса до рамы: {s['reveal_back_to_frame_mm']:.1f} мм.",font=small,fill=ink)
        draw.text((18,565),'Одинаковый вертикальный разрез нижнего узла · улица слева',font=normal,fill=ink)
        r=s.get('revision',{})
        box=(-row['front_setback_m']-.05,.26,-.13,.15)
        scale=min(550/(box[1]-box[0]),172/(box[3]-box[2]))
        _section(draw,18,594,s['source_section'],box,scale,r.get('status')=='drawing_required')
        _section(draw,630,594,s['sample_section'],box,scale,r.get('status')=='drawing_required')
        if r.get('status')=='drawing_required':
            message=r['request']
        elif r:
            message=f"Остаточный зазор нижнего примыкания: {r['gap_mm']:.2f} мм."
        else:
            message='Что оценить: разбивку, видимую ширину рамы, глубину посадки и нижнее примыкание.'
        draw.text((18,817),message,font=normal,fill=ink)
        draw.text((18,850),'Ответ: принять образец / указать правку / отложить.  Расстановки нет.  awaiting_decision',font=small,fill=ink)
        name=f"{tid}-{'revision' if revision else 'review'}.png"
        page.save(stage/name)
        names.append(name)
    return names
