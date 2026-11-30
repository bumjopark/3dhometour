#!/usr/bin/env python3
"""WO-162: bathtub or shower from the printed bathroom names, for homes without a bathroom card.

The rule reads only the OCR bathroom labels of the plan audit. It decides when there are
exactly two labels, their printed readings agree, and the two names point to different kinds
(configs/automation/bath-kind-names.json). Otherwise it returns no entries and the size rule
stays. Numbers the pipeline appends to duplicate names are not printed numbers, so the rule
reads mergedReadings, not the deduplicated label name.
Usage: bath_name_rule.py --audit plan/plan-audit.json [--rule R] [--output auto-bath-kinds.json]
"""
import argparse, hashlib, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULE = ROOT / 'configs/automation/bath-kind-names.json'


def load(path=RULE):
    return json.loads(Path(path).read_text())


def printed(label):
    """The printed reading of one OCR label, or None when its merged readings disagree."""
    readings = {re.sub(r'\s+', '', r) for r in (label.get('mergedReadings') or [label.get('name', '')])}
    return readings.pop() if len(readings) == 1 else None


def name_kind(text, rule):
    """bathtub or shower from one printed name, or None."""
    text = re.sub(r'\s+', '', text or '')
    for kind, words in rule['words'].items():
        if any(w in text for w in words): return kind
    m = re.search(r'(\d+)$', text)
    return rule['number'].get(m[1]) if m else None


def decide(labels, rule):
    """Card entries ({name, water_kind}) for the two bathrooms, or (None, reason)."""
    baths = [l for l in labels if l.get('kind') == 'bath']
    if len(baths) != 2: return None, f'{len(baths)} OCR bathroom labels; the rule needs exactly two'
    texts = [printed(l) for l in baths]
    if None in texts: return None, 'merged readings of one label disagree'
    kinds = [name_kind(t, rule) for t in texts]
    if None in kinds: return None, 'a name gives no kind: ' + ', '.join(t for t, k in zip(texts, kinds) if k is None)
    if kinds[0] == kinds[1]: return None, f'both names point to {kinds[0]}'
    return [{'name': l['name'], 'water_kind': k} for l, k in zip(baths, kinds)], 'decided from printed names: ' + ', '.join(f'{t} -> {k}' for t, k in zip(texts, kinds))


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--audit', type=Path, required=True); p.add_argument('--rule', type=Path, default=RULE); p.add_argument('--output', type=Path)
    a = p.parse_args()
    entries, reason = decide(json.loads(a.audit.read_text()).get('labels', []), load(a.rule))
    if entries and a.output: a.output.write_text(json.dumps({'bathrooms': entries}, ensure_ascii=False, indent=1) + '\n')
    print(json.dumps({'entries': entries, 'reason': reason, 'rule_sha256': sha(a.rule)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
