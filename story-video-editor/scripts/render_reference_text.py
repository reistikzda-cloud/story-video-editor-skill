#!/usr/bin/env python3
"""Render the approved reference layout with current text, using Python + Pillow."""
from pathlib import Path
import argparse,json,os
from PIL import Image,ImageDraw,ImageFont


def resolve_font(explicit,filename):
    if explicit:
        path=Path(explicit).expanduser()
        if not path.is_file():raise ValueError(f'字体不存在：{path}')
        return path
    windows=os.environ.get('WINDIR')
    if windows:
        path=Path(windows)/'Fonts'/filename
        if path.is_file():return path
    raise ValueError(f'找不到字体 {filename}；请用 --font / --punctuation-font 指定实际文件。')


def has_glyph(font,ch):
    mask=font.getmask(ch,mode='L');missing=font.getmask(chr(0x10ffff),mode='L')
    return mask.size!=missing.size or bytes(mask)!=bytes(missing)


def render(layout,texts,font_path,punctuation_path):
    if layout.get('outline',0) or layout.get('shadow',0):
        raise ValueError('本工具复用认可的无描边/阴影版式；新参考请另行实现并校样。')
    width,height=map(int,layout['reference_size']);scale=int(layout.get('supersample',4))
    output=tuple(map(int,layout['output_size']))
    if min(width,height,scale,*output)<=0:raise ValueError('尺寸和采样倍数必须为正数。')
    overlay=Image.new('RGBA',(width*scale,height*scale))
    for st in layout['styles']:
        text=texts.get(st['id'])
        if not isinstance(text,str) or not text.strip():raise ValueError(f'缺少当前文案：{st["id"]}')
        if '\n' in text:raise ValueError(f'{st["id"]}需分成独立行配置，不能含换行。')
        size=round(st['size']*scale)
        main=ImageFont.truetype(str(font_path),size)
        punctuation=ImageFont.truetype(str(punctuation_path),size)
        glyphs=[]
        for ch in text:
            if ch.isspace():glyphs.append((ch,None,st['size']*scale*.25));continue
            font=punctuation if ch in layout.get('punctuation_characters','') else main
            if not has_glyph(font,ch):
                if has_glyph(punctuation,ch):font=punctuation
                else:raise ValueError(f'字体缺字：{ch!r}，请指定兼容字体后再输出。')
            glyphs.append((ch,font,font.getlength(ch)))
        glyph=Image.new('RGBA',(max(800*scale,round(sum(g[2] for g in glyphs)+40*scale)),160*scale))
        draw=ImageDraw.Draw(glyph);x=10*scale
        for ch,font,advance in glyphs:
            if font:draw.text((round(x),105*scale),ch,font=font,fill=st['color'],anchor='ls')
            x+=advance
        bbox=glyph.getbbox()
        if not bbox:raise ValueError(f'没有可见文字：{st["id"]}')
        glyph=glyph.crop(bbox)
        sx=float(st.get('scale_x',1));sy=float(st.get('scale_y',1))
        if sx<=0 or sy<=0:raise ValueError('字形缩放必须大于0。')
        glyph=glyph.resize((round(glyph.width*sx),round(glyph.height*sy)),Image.Resampling.LANCZOS)
        safe=float(layout.get('safe_margin',0))*scale;y=round(st['top']*scale)
        if glyph.width>overlay.width-2*safe:raise ValueError(f'{st["id"]}过长，超出安全宽度；请精简或重新分行，不自动缩字号。')
        if y<0 or y+glyph.height>overlay.height:raise ValueError(f'{st["id"]}超出画面上下边界。')
        overlay.alpha_composite(glyph,((overlay.width-glyph.width)//2,y))
    return overlay.resize(output,Image.Resampling.LANCZOS)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--layout',required=True)
    parser.add_argument('--text-json',required=True)
    parser.add_argument('--font')
    parser.add_argument('--punctuation-font')
    parser.add_argument('--out',required=True)
    args=parser.parse_args()
    try:
        layout=json.loads(Path(args.layout).read_text(encoding='utf-8-sig'))
        texts=json.loads(Path(args.text_json).read_text(encoding='utf-8-sig'))
        font=resolve_font(args.font,layout['font_filename'])
        punct=resolve_font(args.punctuation_font,layout['punctuation_font_filename'])
        out=Path(args.out)
        if out.exists():raise ValueError(f'输出已存在，请使用新版本文件名：{out}')
        result=render(layout,texts,font,punct)
        out.parent.mkdir(parents=True,exist_ok=True)
        with out.open('xb') as f:result.save(f,format='PNG')
        print(json.dumps({'output':str(out.resolve()),'size':result.size,'font':str(font),'punctuation_font':str(punct),'status':'已生成；仍需对照参考与实际画面复核'},ensure_ascii=False))
    except (ValueError,KeyError,OSError) as error:
        parser.exit(1,str(error)+'\n')


if __name__=='__main__':main()
