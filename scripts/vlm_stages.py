"""OpenAI stage selection; unstaged evaluation calls keep their explicit settings."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import vlm_usage

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / 'configs/automation/vlm-stages.json'


def select(config, stage, max_tokens, policy_path=None):
    # Unstaged calls keep their explicit settings and never read the policy.
    if stage is None:
        return config, max_tokens, {}
    path = Path(policy_path or POLICY)
    raw = path.read_bytes(); policy = json.loads(raw)
    entry = policy['stages'][stage]
    model, effort = entry['model'], entry['reasoning_effort']
    if model not in json.loads(vlm_usage.PRICING.read_text())['models'] or effort not in ('none', 'low', 'medium', 'high', 'xhigh'):
        raise ValueError('Unsupported stage model or effort')
    limit = policy['reasoning_max_output_tokens']
    if type(limit) is not int or not 100 <= limit <= 32768:
        raise ValueError('Invalid reasoning output budget')
    tokens = max_tokens if effort == 'none' else max(max_tokens, limit)
    return replace(config, model=model, reasoning_effort=effort), tokens, {
        'model_stage': stage, 'stage_config_path': str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else path.name,
        'stage_config_sha256': hashlib.sha256(raw).hexdigest(), 'max_output_tokens': tokens}


def generator_card_config(model_config, card_model_config=None, disabled=False):
    """An explicit card provider wins; normal builds otherwise use their main (OpenAI) provider."""
    if disabled:
        if card_model_config: raise ValueError('Disabled model card conflicts with an explicit card provider')
        return None
    if card_model_config: return card_model_config
    from vlm_review import load_config
    load_config(model_config)  # refuses any provider other than openai
    return model_config


def scoped_output(output, config_file, stage, sources=()):
    """Prevent local wrapper caches from crossing OpenAI models, policies or source pixels."""
    from vlm_review import load_config
    config = load_config(config_file)
    selected, tokens, info = select(config, stage, 200)
    content = [selected.model, selected.reasoning_effort, tokens, info['stage_config_sha256'],
               *[hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in sources]]
    suffix = hashlib.sha256(json.dumps(content).encode()).hexdigest()[:16]
    output = Path(output)
    return output.with_name(output.name + '-stage-' + suffix)
