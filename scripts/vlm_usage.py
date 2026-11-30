#!/usr/bin/env python3
"""Append-only local VLM accounting. Estimates are not an account billing balance."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import fcntl
import json
import math
import os
from pathlib import Path
import re
from roomtour_settings import usage_ledger

ROOT = Path(__file__).resolve().parents[1]
PRICING = ROOT / 'configs/automation/vlm-pricing.json'


class UsagePolicyError(ValueError):
    """A safe, fixed accounting-policy message without configuration values."""


def utc():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def locked(ledger=None):
    path = Path(ledger) if ledger is not None else usage_ledger()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(path.suffix + '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield path
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def rates(model):
    book = json.loads(PRICING.read_text())
    name = model if model in book['models'] else re.sub(r'-\d{4}-\d{2}-\d{2}$', '', model)
    if name not in book['models']:
        raise UsagePolicyError('OpenAI model has no verified price; request refused')
    return book['models'][name]


def tokens(usage):
    usage = usage or {}
    def number(v):
        return v if type(v) is int and v >= 0 else None
    return number(usage.get('input_tokens', usage.get('prompt_tokens'))), number(usage.get('output_tokens', usage.get('completion_tokens')))


def estimate(provider, model, usage, cache_hit=False):
    if cache_hit:
        return 0.0
    p = rates(model)
    it, ot = tokens(usage)
    if it is None or ot is None:
        return None
    detail = (usage or {}).get('input_tokens_details') or {}
    cached = min(it, max(0, int(detail.get('cached_tokens') or 0)))
    writes = min(it - cached, max(0, int(detail.get('cache_write_tokens') or 0)))
    w12 = min(writes, max(0, int((detail.get('cache_write_tokens_details') or {}).get('ttl_12h_tokens') or 0)))
    inp = (Decimal(it - cached - writes) * Decimal(str(p['input_per_million']))
           + Decimal(cached) * Decimal(str(p['cached_input_per_million']))
           + Decimal(writes - w12) * Decimal(str(p['cache_write_30m_per_million']))
           + Decimal(w12) * Decimal(str(p['cache_write_12h_per_million'])))
    output = Decimal(ot) * Decimal(str(p['output_per_million']))
    if it > p['long_context_threshold']:
        inp *= Decimal(str(p['long_input_multiplier']))
        output *= Decimal(str(p['long_output_multiplier']))
    return float((inp + output) / Decimal(1000000))


def summary(month=None, ledger=None):
    month = month or utc()[:7]
    if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', month):
        raise ValueError('Month must be YYYY-MM')
    path = Path(ledger) if ledger is not None else usage_ledger()
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
    rows = [r for r in rows if r['timestamp'].startswith(month)]
    billed = [r for r in rows if not r['cache_hit']]
    money = sum(Decimal(str(r['estimated_cost_usd'])) for r in billed if r.get('estimated_cost_usd') is not None and r['provider'] == 'openai')
    return {'month': month, 'timezone': 'UTC', 'calls': len(rows), 'cache_hits': sum(r['cache_hit'] for r in rows),
            'network_calls': sum(r.get('attempts', 0) for r in billed),
            'input_tokens': sum(r.get('input_tokens') or 0 for r in billed),
            'output_tokens': sum(r.get('output_tokens') or 0 for r in billed),
            'estimated_openai_usd': float(money),
            'unpriced_openai_responses': sum(r['provider'] == 'openai' and r.get('status') in ('complete', 'incomplete') and r.get('estimated_cost_usd') is None for r in billed),
            'note': 'Local usage only, before credits/taxes; cache hits cost zero. In-flight calls are not yet in this total.'}


def check_budget(provider, model, budget, ledger=None):
    if provider != 'openai':
        raise UsagePolicyError('Unsupported VLM provider')
    rates(model)
    if not math.isfinite(budget) or budget < 0:
        raise UsagePolicyError('Invalid OpenAI monthly budget')
    with locked(ledger) as path:
        total = summary(ledger=path)
        if total['unpriced_openai_responses']:
            raise UsagePolicyError('OpenAI usage missing from an earlier response; reconcile the ledger before more requests')
        if total['estimated_openai_usd'] >= budget:
            raise UsagePolicyError('OpenAI monthly budget reached; request refused')


def append(record, caller, ledger=None):
    hit = record.get('cache') == 'hit'
    it, ot = tokens(record.get('usage'))
    try:
        cost = estimate(record['provider'], record['model'], record.get('usage'), hit)
    except ValueError:
        cost = None
    row = {'timestamp': utc(), 'provider': record['provider'], 'model': record['model'], 'caller': caller,
           'reasoning_effort': record.get('reasoning_effort', 'none'),
           'input_tokens': it, 'output_tokens': ot, 'cache_hit': hit, 'status': record['status'],
           'attempts': record.get('attempts', 0), 'estimated_cost_usd': cost,
           'original_call_at': record.get('original_call_at', record['started_at'])}
    row.update({k: record[k] for k in ('model_stage', 'stage_config_sha256', 'wall_seconds') if k in record and (k != 'wall_seconds' or 'model_stage' in record)})
    run_id = os.environ.get('ROOMTOUR_USAGE_RUN_ID', '')
    if re.fullmatch(r'[0-9a-f]{32}', run_id):
        row['run_id'] = run_id
    with locked(ledger) as path:
        with path.open('a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + '\n')
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['summary'])
    p.add_argument('--month')
    p.add_argument('--ledger', type=Path)
    args = p.parse_args()
    with locked(args.ledger) as ledger:
        print(json.dumps(summary(args.month, ledger), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
