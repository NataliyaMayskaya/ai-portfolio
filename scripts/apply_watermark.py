#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, os, tempfile
from pathlib import Path
from typing import Any
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps, PngImagePlugin
try:
    import pytesseract
    from pytesseract import Output
except ImportError:
    pytesseract = None
    Output = None
SUPPORTED={".jpg",".jpeg",".png",".webp"}
AUTHOR="Наталия Майская"
SUBTITLE="AI VISUAL PORTFOLIO"
MARKER="Nataliya Mayskaya | AI VISUAL PORTFOLIO | adaptive-v2"
FONT_REGULAR="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
CORNERS=("bottom-right","bottom-left","top-right","top-left")
MAX_TEXTURE_SCORE=0.060

def load_font(path:str,size:int)->ImageFont.ImageFont:
    try:return ImageFont.truetype(path,size)
    except OSError:return ImageFont.load_default()

def _zone_box(width:int,height:int,corner:str,box_w:int,box_h:int,margin:int)->tuple[int,int,int,int]:
    x=margin if "left" in corner else width-margin-box_w
    y=margin if "top" in corner else height-margin-box_h
    return x,y,x+box_w,y+box_h

def _texture_score(rgb:np.ndarray)->float:
    arr=rgb.astype(np.float32)
    gray=0.2126*arr[...,0]+0.7152*arr[...,1]+0.0722*arr[...,2]
    gx,gy=np.abs(np.diff(gray,axis=1)),np.abs(np.diff(gray,axis=0))
    edge=(float(gx.mean())+float(gy.mean()))/2.0/255.0
    variation=float(gray.std())/255.0
    channel_spread=float(np.std(arr,axis=2).mean())/255.0
    return 0.55*edge+0.35*variation+0.10*channel_spread

def _detect_text_boxes(image:Image.Image)->list[tuple[int,int,int,int]]|None:
    """OCR corner zones; retry empty zones at 4x to catch small signatures."""
    if pytesseract is None or Output is None:return None
    width,height=image.size
    regions=[
        (0,0,int(width*0.42),int(height*0.22)),
        (int(width*0.58),0,width,int(height*0.22)),
        (0,int(height*0.78),int(width*0.42),height),
        (int(width*0.58),int(height*0.78),width,height),
    ]
    boxes=[]
    try:
        for left,top,right,bottom in regions:
            crop=image.convert("RGB").crop((left,top,right,bottom))
            region_boxes=[]
            for scale in (2,4):
                enlarged=crop.resize((crop.width*scale,crop.height*scale))
                data=pytesseract.image_to_data(enlarged,lang="rus+eng",config="--psm 11",output_type=Output.DICT)
                region_boxes=[]
                for i,raw_conf in enumerate(data.get("conf",[])):
                    try:confidence=float(raw_conf)
                    except (TypeError,ValueError):continue
                    text=str(data.get("text",[""])[i]).strip()
                    if confidence<35 or not text:continue
                    x=left+int(data["left"][i]/scale)
                    y=top+int(data["top"][i]/scale)
                    w=max(1,int(data["width"][i]/scale))
                    h=max(1,int(data["height"][i]/scale))
                    if w>=5 and h>=5:region_boxes.append((x,y,x+w,y+h))
                if region_boxes:break
            boxes.extend(region_boxes)
    except Exception:return None
    return boxes

def _overlaps(a:tuple[int,int,int,int],b:tuple[int,int,int,int],padding:int=8)->bool:
    ax1,ay1,ax2,ay2=a;bx1,by1,bx2,by2=b
    return not(ax2+padding<=bx1 or bx2+padding<=ax1 or ay2+padding<=by1 or by2+padding<=ay1)

def assess_placement(image:Image.Image,box_w:int,box_h:int,margin:int)->dict[str,Any]:
    rgb=image.convert("RGB")
    text_boxes=_detect_text_boxes(rgb)
    if text_boxes is None:return {"safe":False,"chosen":None,"candidates":[],"reason":"ocr-unavailable"}
    width,height=rgb.size
    small=rgb.resize((max(64,width//2),max(128,height//2)))
    scale_x,scale_y=small.width/width,small.height/height
    scores=[]
    for corner in CORNERS:
        x1,y1,x2,y2=_zone_box(width,height,corner,box_w,box_h,margin)
        halo_x,halo_y=max(1,round(box_w*0.25)),max(1,round(box_h*0.35))
        hx1,hy1=max(0,x1-halo_x),max(0,y1-halo_y)
        hx2,hy2=min(width,x2+halo_x),min(height,y2+halo_y)
        sx1,sy1=max(0,int(hx1*scale_x)),max(0,int(hy1*scale_y))
        sx2=min(small.width,max(sx1+1,int(hx2*scale_x)))
        sy2=min(small.height,max(sy1+1,int(hy2*scale_y)))
        patch=np.asarray(small.crop((sx1,sy1,sx2,sy2)),dtype=np.uint8)
        score=_texture_score(patch)
        text_overlap=any(_overlaps((x1,y1,x2,y2),tb) for tb in text_boxes)
        if text_overlap:score+=1.0
        scores.append({"corner":corner,"score":round(score,5),"box":[x1,y1,x2,y2],"text_overlap":text_overlap})
    scores.sort(key=lambda item:item["score"])
    best=scores[0]
    safe=best["score"]<=MAX_TEXTURE_SCORE and not best["text_overlap"]
    return {"safe":safe,"chosen":best["corner"] if safe else None,"best_score":best["score"],
            "candidates":scores,"reason":"quiet-area-found" if safe else "no-confident-quiet-area"}

def _contrast_ink(image:Image.Image,box:tuple[int,int,int,int])->tuple[tuple[int,int,int,int],tuple[int,int,int,int]]:
    sample=np.asarray(image.convert("RGB").crop(box),dtype=np.float32)
    lum=0.2126*sample[...,0]+0.7152*sample[...,1]+0.0722*sample[...,2]
    if float(lum.mean())>=128:return (25,25,25,205),(255,255,255,95)
    return (255,255,255,220),(0,0,0,110)

def _has_marker(source:Image.Image)->bool:
    exif=source.getexif()
    return MARKER in str(exif.get(270,"")) or MARKER in str(source.info.get("portfolio_watermark",""))

def apply(path:Path,dry_run:bool=False)->dict[str,Any]:
    result:dict[str,Any]={"file":str(path),"status":"skipped"}
    if path.suffix.lower() not in SUPPORTED or not path.is_file():
        result.update(reason="unsupported-or-missing");return result
    with Image.open(path) as source:
        if _has_marker(source):
            result.update(status="already-watermarked",reason="marker-present");return result
        exif=source.getexif()
        image=ImageOps.exif_transpose(source).convert("RGBA")
        width,height=image.size
        if width<360 or height<240:
            result.update(status="manual-review",reason="image-too-small",size=[width,height]);return result
        name_size,sub_size=max(15,round(width*0.019)),max(9,round(width*0.009))
        margin,gap=max(14,round(min(width,height)*0.025)),max(3,round(width*0.003))
        name_font,sub_font=load_font(FONT_REGULAR,name_size),load_font(FONT_BOLD,sub_size)
        probe=ImageDraw.Draw(image)
        nb,sb=probe.textbbox((0,0),AUTHOR,font=name_font),probe.textbbox((0,0),SUBTITLE,font=sub_font)
        name_w,name_h=nb[2]-nb[0],nb[3]-nb[1]
        sub_w,sub_h=sb[2]-sb[0],sb[3]-sb[1]
        block_w,block_h=max(name_w,sub_w),name_h+gap+sub_h
        if block_w>width*0.34 or block_h>height*0.16:
            result.update(status="manual-review",reason="signature-does-not-fit");return result
        assessment=assess_placement(image,block_w,block_h,margin)
        result["assessment"]=assessment
        if not assessment["safe"]:
            result.update(status="manual-review",reason=assessment["reason"]);return result
        box=tuple(assessment["candidates"][0]["box"]);x,y=box[0],box[1]
        ink,outline=_contrast_ink(image,box)
        if dry_run:
            result.update(status="would-watermark",box=list(box),ink="light" if ink[0]>128 else "dark");return result
        draw=ImageDraw.Draw(image)
        draw.text((x,y),AUTHOR,font=name_font,fill=ink,stroke_width=1,stroke_fill=outline)
        draw.text((x,y+name_h+gap),SUBTITLE,font=sub_font,fill=ink,stroke_width=1,stroke_fill=outline)
        exif[270],exif[274]=MARKER,1
        suffix=path.suffix.lower()
        fd,tmp_name=tempfile.mkstemp(prefix=path.stem+".",suffix=suffix,dir=str(path.parent));os.close(fd)
        try:
            save_kwargs={}
            if source.info.get("icc_profile"):save_kwargs["icc_profile"]=source.info["icc_profile"]
            if suffix in {".jpg",".jpeg"}:
                image.convert("RGB").save(tmp_name,quality=95,optimize=True,exif=exif.tobytes(),**save_kwargs)
            elif suffix==".webp":
                image.save(tmp_name,quality=95,method=6,exif=exif.tobytes(),**save_kwargs)
            else:
                pnginfo=PngImagePlugin.PngInfo();pnginfo.add_text("portfolio_watermark",MARKER)
                image.save(tmp_name,optimize=True,pnginfo=pnginfo,exif=exif.tobytes(),**save_kwargs)
            os.replace(tmp_name,path)
        finally:
            if os.path.exists(tmp_name):os.unlink(tmp_name)
        result.update(status="watermarked",box=list(box),ink="light" if ink[0]>128 else "dark",size=[width,height])
        return result

def main()->int:
    parser=argparse.ArgumentParser()
    parser.add_argument("--apply",action="store_true",help="Write the watermark to the specified image copies; without this flag only assess placement")
    parser.add_argument("--report",type=Path,help="Write JSON report to this path")
    parser.add_argument("files",nargs="*")
    args=parser.parse_args()
    results=[apply(Path(name),dry_run=not args.apply) for name in args.files]
    for item in results:print(json.dumps(item,ensure_ascii=False))
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
    return 0
if __name__=="__main__":raise SystemExit(main())
