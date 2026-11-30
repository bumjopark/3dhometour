"""GPU semantic sky masks, conservative RGB edge refinement; never generate RGB."""
import json, hashlib
from pathlib import Path
import numpy as np
import cv2
from PIL import Image

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')

def refine_sky(rgb,alpha,labels,names,cfg):
    luma=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    sky=np.isin(labels,[i for i,n in names.items() if n=='sky'])&(alpha>8)&(luma>=cfg['sky_luminance_min'])
    visible=alpha>128
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    blue=(hsv[:,:,0]>=cfg['blue_hue_range'][0])&(hsv[:,:,0]<=cfg['blue_hue_range'][1])&(hsv[:,:,1]/255>=cfg['blue_saturation_min'])
    fraction=float((sky&visible).sum()/max(1,visible.sum()))
    blue_fraction=float((blue&sky&visible).sum()/max(1,(sky&visible).sum()))
    signed=rgb.astype('int16')
    cyan=(hsv[:,:,1]/255>=cfg['preserve_cyan_saturation_min'])&((signed[:,:,1]-signed[:,:,0])>=cfg['preserve_cyan_green_minus_red'])&((signed[:,:,2]-signed[:,:,1])<=cfg['preserve_cyan_blue_minus_green_max'])
    blue|=cyan
    blue_fraction=float((blue&sky&visible).sum()/max(1,(sky&visible).sum()))
    info={'observed_sky_fraction':fraction,'blue_fraction_of_sky':blue_fraction}
    if fraction<cfg['minimum_observed_sky_fraction']:return np.zeros(alpha.shape,np.uint8),{**info,'classification':'cropped-or-illustrative','action':'fill unobserved sky only'}
    if blue_fraction>=cfg['preserve_blue_fraction']:return np.zeros(alpha.shape,np.uint8),{**info,'classification':'observed-blue','action':'preserve all photographed sky pixels'}
    k=np.ones((2*cfg['refinement_band_pixels']+1,)*2,np.uint8)
    core=cv2.erode(sky.astype('uint8'),k)>0;extent=cv2.dilate(sky.astype('uint8'),k)>0
    # Definite foreground buildings/vegetation stay outside the replacement.
    gc=np.full(alpha.shape,cv2.GC_BGD,np.uint8);gc[extent]=cv2.GC_PR_BGD;gc[sky]=cv2.GC_PR_FGD;gc[core]=cv2.GC_FGD
    # Dark thin antenna/tree pixels can be below the semantic model resolution.
    thin=(luma<float(np.median(luma[sky]))-cfg['thin_object_luminance_below_sky'])
    gc[thin]=cv2.GC_BGD
    if core.any() and (~extent).any():
        cv2.grabCut(rgb,gc,None,np.zeros((1,65),np.float64),np.zeros((1,65),np.float64),cfg['grabcut_iterations'],cv2.GC_INIT_WITH_MASK)
        refined=np.isin(gc,[cv2.GC_FGD,cv2.GC_PR_FGD])&(alpha>8)
    else:refined=sky
    # A one-pixel soft edge avoids a wide bright halo; no dilation over objects.
    distance=cv2.distanceTransform(refined.astype('uint8'),cv2.DIST_L2,3)
    mask=np.clip(distance,0,1)*255
    return mask.astype('uint8'),{**info,'classification':'observed-overcast','action':'replace sky mask only','replaced_pixels':int(refined.sum()),'refinement_changed_pixels':int((refined!=sky).sum())}

def run(folder,root,job):
    import torch
    from transformers import AutoImageProcessor, UperNetForSemanticSegmentation
    cv2.setNumThreads(2);torch.set_num_threads(2);cfg=job['settings'];out=folder/'analysis';out.mkdir()
    cache=root/'models/clear-sky';processor=AutoImageProcessor.from_pretrained(cfg['model'],revision=cfg['revision'],cache_dir=cache)
    model=UperNetForSemanticSegmentation.from_pretrained(cfg['model'],revision=cfg['revision'],cache_dir=cache,use_safetensors=True).cuda().eval()
    names={int(k):v for k,v in model.config.id2label.items()};rows=[];cache={}
    def infer(image):
        with torch.inference_mode():
            logits=model(**processor(images=Image.fromarray(image),return_tensors='pt').to('cuda')).logits
            return torch.nn.functional.interpolate(logits,size=image.shape[:2],mode='bilinear',align_corners=False).argmax(1)[0].cpu().numpy()
    for a in job['assets']:
        p=folder/a['file'];assert sha(p)==a['sha256'];rgba=np.array(Image.open(p).convert('RGBA'));rgb=rgba[:,:,:3].copy();alpha=rgba[:,:,3]
        inp=rgb.copy();inp[alpha<8]=[190,207,223]
        if a.get('registered_sources'):
            from project_sky_labels import projected_labels
            labels=projected_labels(folder,a,(alpha.shape[1],alpha.shape[0]),infer,cache,names)
        else:labels=infer(inp)
        mask,info=refine_sky(rgb,alpha,labels,names,cfg)
        name=Path(a['file']).stem+'-mask.webp';Image.fromarray(mask).save(out/name,'WEBP',lossless=True)
        Image.fromarray(labels.astype('uint8')).save(out/(Path(a['file']).stem+'-labels.png'))
        rows.append({**a,**info,'mask':name,'mask_sha256':sha(out/name),'pixels':list(Image.open(p).size)})
        dump(out/'report.json',{'status':'running','assets':rows})
    result={'status':'completed','assets':rows,'settings':cfg,'gpu_name':torch.cuda.get_device_name(),'vram_peak_allocated_bytes':torch.cuda.max_memory_allocated(),'model_license':cfg['model_license'],'labels':names}
    dump(out/'report.json',result);return result
