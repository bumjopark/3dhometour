"""Bounded retry on the generator-selected original figure, never a hand crop."""
import argparse, copy, json
from pathlib import Path
from PIL import Image, ImageDraw
from vlm_input_card import ROOT, sha, save, write_card

POLICY = ROOT / 'configs/automation/selected-figure-card.json'


def crop_selected(original, generator_plan, evidence, output):
    original, generator_plan, evidence, output = map(Path, (original, generator_plan, evidence, output))
    report = json.loads(evidence.read_text())
    if report['source_plan_sha256'] != sha(generator_plan):
        raise ValueError('Selected figure source hash mismatch')
    box = report['selected']['box']
    with Image.open(original) as source, Image.open(generator_plan) as normalized:
        source = source.convert('RGB'); normalized = normalized.convert('RGB')
        if source.size != normalized.size or source.tobytes() != normalized.tobytes():
            raise ValueError('Selected figure coordinate system differs from original')
        w,h = source.size
        if (not isinstance(box,list) or len(box)!=4 or any(type(v) is not int for v in box)
                or not (0<=box[0]<box[2]<=w and 0<=box[1]<box[3]<=h)):
            raise ValueError('Invalid generator-selected figure box')
        info = {'source_box':box, 'original_sha256':sha(original), 'evidence_path':str(evidence),
                'evidence_sha256':sha(evidence), 'source_size':[w,h], 'resized':False}
        if box == [0,0,w,h]: return None, {**info, 'reason':'selected-figure-is-full-sheet'}
        output.mkdir(parents=True,exist_ok=False)
        crop = output/'selected-figure.png'; source.crop(box).save(crop)
        overlay=source.copy(); ImageDraw.Draw(overlay).rectangle(box,outline=(230,45,45),width=3)
        overlay.save(output/'selected-figure-overlay.jpg',quality=90)
        info.update(crop_path=str(crop),crop_sha256=sha(crop),overlay=str(output/'selected-figure-overlay.jpg'))
        save(output/'crop.json',info)
        return crop,info


def retry_selected(meta, model_config, audit, original, generator_plan, evidence, output):
    """Called only after the normal full-sheet stage and plan-evidence selection."""
    policy=json.loads(POLICY.read_text()); audit=copy.deepcopy(audit)
    if not policy['enabled'] or audit.get('source')!='no-card-fallback' or 'room_names' in meta or 'bathrooms' in meta:
        return None,audit
    # Normal use requires two invalid full-sheet answers; the diagnostic skip
    # is explicit, fixtures-only, and never a CLI default.
    if not audit.get('diagnostic_skip_full_sheet'):
        attempts=audit.get('attempts',[])
        if len(attempts)!=2 or any(a['valid'] for a in attempts): return None,audit
    if not Path(evidence).is_file():
        audit['selected_figure_retry']={'reason':'no-selected-figure-evidence'};return None,audit
    try:
        if Path(output).exists():
            raise FileExistsError('Selected figure retry output already exists')
        crop,info=crop_selected(original,generator_plan,evidence,Path(output)/'crop')
    except (ValueError,KeyError,TypeError,OSError) as error:
        audit['selected_figure_retry']={'reason':'crop-failed-no-card',
            'error_type':type(error).__name__,'message':str(error),
            'policy_sha256':sha(POLICY),'model_called':False}
        return None,audit
    audit['selected_figure_retry']={**info,'policy_sha256':sha(POLICY),'model_called':False}
    if crop is None: return None,audit
    card,retry=write_card(meta,model_config,Path(output)/'answers',source_plan=crop,cache=None,
        image_source='selected-figure',source_box=info['source_box'],max_attempts=policy['max_attempts'])
    full_count=audit.get('question_count',0)
    merged={**retry,'question_count':full_count+retry['question_count'],
            'full_sheet':audit,'selected_figure_retry':{**info,'policy_sha256':sha(POLICY),'model_called':True,
                'questions':retry['question_count'],'accepted':card is not None}}
    if card: card.update(question_count=merged['question_count'])
    return card,merged


def selection_matches(audit, box):
    return audit.get('image_source')!='selected-figure' or audit['source_box']==box


class SelectedFigureChanged(Exception):
    def __init__(self, reason, audit, raw_ocr, manifest):
        super().__init__(reason)
        self.audit=copy.deepcopy(audit);self.raw_ocr=Path(raw_ocr);self.manifest=Path(manifest)


def replay_without_card(args, error, runner):
    """Preserve the rejected run, then rebuild normally without another card call."""
    out=args.output.resolve();archive=out.with_name(out.name+'-selected-card-rejected')
    if archive.exists():raise ValueError('Rejected card evidence already exists')
    def relocated(value):
        if isinstance(value,dict):return {k:relocated(v) for k,v in value.items()}
        if isinstance(value,list):return [relocated(v) for v in value]
        if isinstance(value,str):
            for prefix,replacement in ((str(out),str(archive)),(str(out.relative_to(ROOT)),str(archive.relative_to(ROOT)))):
                if value==prefix or value.startswith(prefix+'/'):return replacement+value[len(prefix):]
        return value
    audit=relocated(error.audit)
    audit.update(source='no-card-fallback',discarded=True,discard_reason=str(error),rejected_run=str(archive))
    raw=Path(relocated(str(error.raw_ocr.resolve())))
    out.rename(archive)
    replay=argparse.Namespace(**vars(args));replay.manifest=error.manifest;replay.ocr_cache=raw
    replay.card_model_config=None;replay.card_selected_figure_control=False
    replay.no_model_card=True
    replay.card_selected_figure_fault=None
    try:
        runner(replay)
    finally:
        if out.is_dir():
            save(out/'auto-card.json',{'room_names':[],'bathrooms':[],'status':'discarded',**audit})
            report_path=out/'report.json'
            if report_path.is_file():
                report=json.loads(report_path.read_text());report['input_card']=audit;save(report_path,report)
            frozen_path=out/'frozen.json'
            if frozen_path.is_file():
                frozen=json.loads(frozen_path.read_text());frozen['input_card']=audit;save(frozen_path,frozen)
