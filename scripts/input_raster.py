"""Lossless decoded-raster intake, retaining the submitted source and manifest."""
import hashlib,json
from pathlib import Path
from PIL import Image

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def pixels(image):
    mode='RGBA' if 'A' in image.getbands() or 'transparency' in image.info else 'RGB'
    result=image.convert(mode)
    return result,hashlib.sha256(result.tobytes()).hexdigest()
def normalize_manifest(manifest,output,root,policy):
    root=Path(root).resolve();manifest=Path(manifest).resolve();output=Path(output).resolve()
    if not manifest.is_relative_to(root) or not output.is_relative_to(root):raise ValueError('Project-local input and output required')
    meta=json.loads(manifest.read_text());original=root/meta['plan'];source=original.resolve()
    if not source.is_relative_to(root) or original.is_symlink() or not source.is_file():raise ValueError('Private regular source image required')
    if source.suffix.lower() not in policy['accepted_suffixes']:raise ValueError('Unsupported original raster suffix')
    with Image.open(source) as im:
        source_format=im.format;frames=getattr(im,'n_frames',1)
        if source_format not in policy['accepted_formats']:raise ValueError('Unsupported original raster encoding')
        if frames>policy['maximum_frames']:raise ValueError('Multiple image frames/pages need a single original plan input')
        if im.mode in ('I','F','I;16','I;16B','I;16L'):raise ValueError('High bit depth raster requires an explicit lossless intake policy')
        im.load();decoded,pixel_sha=pixels(im);profile=im.info.get('icc_profile')
    audit={'changed':source_format not in policy['passthrough_formats'],'original_manifest':str(manifest.relative_to(root)),'original_manifest_sha256':sha(manifest),'original_plan':str(source.relative_to(root)),'original_plan_sha256':sha(source),'original_format':source_format,'frames':frames,'pixel_mode':decoded.mode,'pixel_size':list(decoded.size),'decoded_pixel_sha256':pixel_sha,'resized':False,'exif_orientation_applied':False,'generative_operation':False}
    if not audit['changed']:return manifest,meta,audit
    output.mkdir(parents=True,exist_ok=False);target=output/'plan.png';options={'icc_profile':profile} if profile else {}
    decoded.save(target,format=policy['normalization_format'],**options)
    with Image.open(target) as restored:
        copy,restored_sha=pixels(restored)
        if copy.mode!=decoded.mode or copy.size!=decoded.size or restored_sha!=pixel_sha:raise ValueError('Raster normalization changed decoded pixels')
    derived={**meta,'plan':str(target.relative_to(root))};effective=output/'manifest.json';effective.write_text(json.dumps(derived,ensure_ascii=False,indent=2)+'\n')
    audit.update(effective_manifest=str(effective.relative_to(root)),effective_manifest_sha256=sha(effective),effective_plan=str(target.relative_to(root)),effective_plan_sha256=sha(target),effective_decoded_pixel_sha256=restored_sha,pixels_identical=True)
    (output/'normalization.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n')
    if sha(source)!=audit['original_plan_sha256'] or sha(manifest)!=audit['original_manifest_sha256']:raise ValueError('Original source or manifest changed during normalization')
    return effective,derived,audit
