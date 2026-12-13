"""Local Windows OCR via the installed WinRT engine, on the bounded PDF worker.

Recognized text is derived evidence, never the source's native text layer.
No package download, external service, arbitrary command or document code runs.
"""
from __future__ import annotations
import base64
import json
import math
import os
from pathlib import Path
import platform

MAX_PIXELS=8_000_000
MAX_WORDS=20000
MAX_CHARS=200000

SCRIPT=r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null=[Windows.Storage.Streams.IRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]
$asTask=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Length -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function AwaitOperation($operation,$type) {
  $task=$asTask.MakeGenericMethod($type).Invoke($null,@($operation))
  $task.Wait()
  return $task.Result
}
$stream=$null;$bitmap=$null;$languageTag=''
try {
 $available=@([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | ForEach-Object {$_.LanguageTag})
 $requested=[string]$env:GG_KNOWLEDGE_OCR_LANGUAGE
 if($requested.Length -gt 0){
   if($available -notcontains $requested){@{status='LANGUAGE_MISSING';available_languages=$available;requested_language=$requested}|ConvertTo-Json -Compress;exit 0}
   $engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new($requested))
 }else{$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()}
 if($null -eq $engine){@{status='LANGUAGE_MISSING';available_languages=$available;requested_language=$requested}|ConvertTo-Json -Compress;exit 0}
 $languageTag=$engine.RecognizerLanguage.LanguageTag
 $file=AwaitOperation ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:GG_KNOWLEDGE_OCR_INPUT)) ([Windows.Storage.StorageFile])
 $stream=AwaitOperation ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
 $decoder=AwaitOperation ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
 $bitmap=AwaitOperation ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
 if($bitmap.PixelWidth -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension -or $bitmap.PixelHeight -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension -or [long]$bitmap.PixelWidth*$bitmap.PixelHeight -gt 8000000){throw 'OCR_RASTER_LIMIT'}
 $recognized=AwaitOperation ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
 $words=[System.Collections.Generic.List[Object]]::new();$lines=@()
 $lineId=0
 foreach($line in $recognized.Lines){
   $wordId=0
   $lineWords=@()
   foreach($word in $line.Words){
     if($words.Count -ge 20000){throw 'OCR_WORD_LIMIT'}
     $rect=$word.BoundingRect
     $words.Add(@{text=$word.Text;x=$rect.X;y=$rect.Y;width=$rect.Width;height=$rect.Height;line_id=$lineId;word_id=$wordId})
     $wordId+=1
     $lineWords+=$word.Text
   }
   $lines+=($lineWords -join ' ')
   $lineId+=1
 }
 @{status='OCR_READY';language=$engine.RecognizerLanguage.LanguageTag;available_languages=$available;
   width=$bitmap.PixelWidth;height=$bitmap.PixelHeight;words=$words;lines=$lines;angle=$recognized.TextAngle;max_image_dimension=[Windows.Media.Ocr.OcrEngine]::MaxImageDimension}|ConvertTo-Json -Compress -Depth 6
}catch{
 $reason=if($_.Exception.Message -match 'OCR_RASTER_LIMIT'){'OCR_RASTER_LIMIT'}elseif($_.Exception.Message -match 'OCR_WORD_LIMIT'){'OCR_WORD_LIMIT'}else{'OCR_ENGINE_ERROR'}
 @{status='ERROR';reason=$reason;language=$languageTag}|ConvertTo-Json -Compress
}finally{
 if($null -ne $bitmap){$bitmap.Dispose()}
 if($null -ne $stream){$stream.Dispose()}
}
"""


def _original_word_polygon(rect,angle,width,height):
    # Microsoft OcrResult.TextAngle / official OCR sample: rotate the text
    # overlay clockwise around the image center, leaving its raster untouched.
    theta=math.radians(math.remainder(angle,360.0));cosine=math.cos(theta);sine=math.sin(theta)
    cx,cy=width/2,height/2;x,y,w,h=rect
    points=[]
    for px,py in ((x,y),(x+w,y),(x+w,y+h),(x,y+h)):
        dx,dy=px-cx,py-cy
        points.append([cx+dx*cosine-dy*sine,cy+dx*sine+dy*cosine])
    # Clip only the overlay polygon to the unchanged original raster.
    for axis,boundary,lower in ((0,0,True),(0,width,False),(1,0,True),(1,height,False)):
        if not points:return None
        output=[];previous=points[-1]
        previous_inside=previous[axis]>=boundary if lower else previous[axis]<=boundary
        for current in points:
            current_inside=current[axis]>=boundary if lower else current[axis]<=boundary
            if current_inside!=previous_inside:
                ratio=(boundary-previous[axis])/(current[axis]-previous[axis])
                intersection=[previous[0]+ratio*(current[0]-previous[0]),previous[1]+ratio*(current[1]-previous[1])]
                intersection[axis]=boundary;output.append(intersection)
            if current_inside:output.append(current)
            previous,previous_inside=current,current_inside
        points=output
    if len(points)<3:return None
    left=min(point[0] for point in points);top=min(point[1] for point in points)
    right=max(point[0] for point in points);bottom=max(point[1] for point in points)
    if right<=left or bottom<=top:return None
    return {'rect':[left/width,top/height,(right-left)/width,(bottom-top)/height],
            'polygon':[[point[0]/width,point[1]/height] for point in points]}


def recognize(path:Path,language=''):
    if os.name!='nt':return {'status':'ERROR','reason':'OCR_ENGINE_UNAVAILABLE'}
    if not isinstance(language,str) or len(language)>40 or any(not(c.isalnum() or c=='-') for c in language):
        return {'status':'ERROR','reason':'OCR_LANGUAGE_INVALID'}
    from PIL import Image
    from backend.platform_process import run_bounded
    if not path.is_file() or not 0<path.stat().st_size<=64*1024*1024:return {'status':'ERROR','reason':'OCR_RASTER_LIMIT'}
    with Image.open(path) as image:
        width,height=image.size
        if width*height>MAX_PIXELS:return {'status':'ERROR','reason':'OCR_RASTER_LIMIT'}
        extrema=image.convert('RGB').getextrema()
        blank=all(low>=254 and high-low<=1 for low,high in extrema)
    encoded=base64.b64encode(SCRIPT.encode('utf-16-le')).decode('ascii')
    exe=Path(os.environ.get('SystemRoot','C:/Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe'
    if not exe.is_file():return {'status':'ERROR','reason':'OCR_ENGINE_UNAVAILABLE'}
    code,out,err,trigger=run_bounded([str(exe),'-NoProfile','-NonInteractive','-EncodedCommand',encoded],
        cwd=path.parent,env={'GG_KNOWLEDGE_OCR_INPUT':str(path),'GG_KNOWLEDGE_OCR_LANGUAGE':language,
        'PYTHONUTF8':'1'},timeout=28,max_output_bytes=4*1024*1024)
    if trigger!='NONE':return {'status':'ERROR','reason':'OCR_'+trigger}
    try:result=json.loads(out.decode('utf-8-sig'))
    except (ValueError,UnicodeError):return {'status':'ERROR','reason':'OCR_ENGINE_ERROR'}
    if not isinstance(result,dict):return {'status':'ERROR','reason':'OCR_ENGINE_ERROR'}
    if result.get('status')=='OCR_READY' and (result.get('width')!=width or result.get('height')!=height):
        return {'status':'ERROR','reason':'OCR_RASTER_MISMATCH'}
    result.update(engine='Windows.Media.Ocr',os_build=platform.version(),requested_language=language,
                  input_width=width,input_height=height,language=result.get('language',''))
    if result.get('status') not in {'OCR_READY','LANGUAGE_MISSING'}:return result
    if result['status']=='LANGUAGE_MISSING':return result
    words=result.get('words')
    if not isinstance(words,list) or len(words)>MAX_WORDS:return {'status':'ERROR','reason':'OCR_WORD_LIMIT'}
    angle=result.get('angle')
    if angle is None:angle=0
    if type(angle) not in (int,float) or not math.isfinite(angle):return {'status':'ERROR','reason':'OCR_ANGLE_INVALID'}
    # Construct offsets from the actual words. They are Python code points;
    # geometry is normalized against exactly the raster recognized above.
    text='';output=[];previous_line=None;previous_word=-1
    for word in words:
        value=word.get('text') if isinstance(word,dict) else None
        if not isinstance(value,str) or not value or len(value)>2000:return {'status':'ERROR','reason':'OCR_WORD_INVALID'}

        rect=[word.get('x'),word.get('y'),word.get('width'),word.get('height')]
        if any(type(n) not in (int,float) or not math.isfinite(n) for n in rect):return {'status':'ERROR','reason':'OCR_REGION_INVALID'}
        x,y,w,h=rect
        if min(x,y)<0 or min(w,h)<=0 or x>=width or y>=height or x+w>width or y+h>height:return {'status':'ERROR','reason':'OCR_REGION_INVALID'}
        geometry=_original_word_polygon(rect,angle,width,height)
        if geometry is None:return {'status':'ERROR','reason':'OCR_REGION_INVALID'}
        line_id=word.get('line_id');word_id=word.get('word_id')
        if type(line_id) is not int or type(word_id) is not int or min(line_id,word_id)<0:return {'status':'ERROR','reason':'OCR_LINE_ID_INVALID'}
        if previous_line is None:
            if line_id!=0 or word_id!=0:return {'status':'ERROR','reason':'OCR_LINE_ID_INVALID'}
        elif line_id==previous_line:
            if word_id!=previous_word+1:return {'status':'ERROR','reason':'OCR_LINE_ID_INVALID'}
        elif line_id!=previous_line+1 or word_id!=0:return {'status':'ERROR','reason':'OCR_LINE_ID_INVALID'}
        if text:text+='\n' if line_id!=previous_line else ' '
        previous_line=line_id;previous_word=word_id
        start=len(text);text+=value
        output.append({'text':value,'start':start,'end':len(text),'line_id':line_id,'word_id':word_id,
                       'engine_rect':rect,'rect':geometry['rect'],'polygon':geometry['polygon'],
                       'rect_basis':'TEXTANGLE_OVERLAY_ON_ORIGINAL_RASTER'})
        if len(text)>MAX_CHARS:return {'status':'ERROR','reason':'OCR_TEXT_LIMIT'}
    result.update(status='OCR_READY' if output else 'BLANK' if blank else 'NO_TEXT',text=text,words=output,line_identity_basis='WINRT_LINES_ENUMERATION',
                  blank_basis='UNIFORM_WHITE_RASTER' if blank else 'NOT_UNIFORM_WHITE',
                  overlay_rotation={'clockwise_degrees':angle,'center':[width/2,height/2],'basis':'Windows.Media.Ocr.OcrResult.TextAngle'})
    result.pop('lines',None)
    return result
