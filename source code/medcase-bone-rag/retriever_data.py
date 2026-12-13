"""Source-disjoint weak supervision and retrieval metrics, without ML dependencies."""

import hashlib
import json
import math
import random
import re


def source_splits(cases, seed=42):
    """Keep identical case presentations together even if published under other IDs."""
    groups: dict[str, list[str]] = {}
    seen_ids = set()
    for case in cases:
        case_id = case['case_id']
        if case_id in seen_ids:
            raise ValueError(f'Duplicate source ID: {case_id}')
        seen_ids.add(case_id)
        normalized = ' '.join(re.findall(r'\w+', case['case_prompt'].lower()))
        if not normalized:
            raise ValueError('Empty case presentation')
        key = hashlib.sha256(normalized.encode()).hexdigest()
        groups.setdefault(key, []).append(case_id)
    keys = sorted(groups)
    if len(keys) < 20:
        raise ValueError('Need at least 20 distinct case presentations')
    random.Random(seed).shuffle(keys)
    n_fit, n_dev = int(.8 * len(keys)), max(1, int(.1 * len(keys)))
    assignments = {}
    for i, key in enumerate(keys):
        split = 'fit' if i < n_fit else 'dev' if i < n_fit + n_dev else 'test'
        for case_id in groups[key]:
            assignments[case_id] = split
    return assignments


def parse_generated_question(text):
    """Strictly accept one Vietnamese question; preserve bad output for audit elsewhere."""
    match = re.search(r'\{.*\}', text, flags=re.DOTALL)
    if not match:
        raise ValueError('Teacher did not return JSON')
    question = json.loads(match.group()).get('question_vi')
    if not isinstance(question, str):
        raise TypeError('question_vi must be a string')
    question = question.strip()
    if not 40 <= len(question) <= 650:
        raise ValueError('Question length outside 40..650 characters')
    if not re.search(r'[\u00c0-\u024f\u1e00-\u1eff]', question):
        raise ValueError('Question does not contain Vietnamese diacritics')
    if re.search(r'PMC\d+|https?://', question, flags=re.IGNORECASE):
        raise ValueError('Question leaks document identifier')
    return question


def distinct_source_ranking(scores, chunks):
    seen, result = set(), []
    for i in sorted(range(len(scores)), key=lambda i: (-float(scores[i]), i)):
        source_id = chunks[i]['case_id']
        if source_id not in seen:
            seen.add(source_id)
            result.append(source_id)
    return result


def retrieval_metrics(rankings, relevant):
    """One weakly relevant original article per generated, source-specific query."""
    if not rankings or len(rankings) != len(relevant):
        raise ValueError('Need equally sized nonempty rankings and relevance labels')
    totals = {'recall_at_1': 0.0, 'recall_at_5': 0.0, 'recall_at_10': 0.0,
              'mrr_at_10': 0.0, 'ndcg_at_10': 0.0}
    for ranking, target in zip(rankings, relevant):
        if len(ranking) != len(set(ranking)):
            raise ValueError('Ranked sources must be unique')
        rank = ranking.index(target) + 1 if target in ranking else math.inf
        for k in (1, 5, 10):
            totals[f'recall_at_{k}'] += int(rank <= k)
        if rank <= 10:
            totals['mrr_at_10'] += 1 / rank
            totals['ndcg_at_10'] += 1 / math.log2(rank + 1)
    return {key: value / len(rankings) for key, value in totals.items()}


def build_training_rows(pairs, chunks, assignments, split):
    by_chunk = {chunk['chunk_id']: chunk for chunk in chunks}
    rows = []
    for pair in pairs:
        if assignments[pair['case_id']] == split:
            chunk = by_chunk[pair['chunk_id']]
            if chunk['case_id'] != pair['case_id']:
                raise ValueError('Positive chunk belongs to a different source')
            rows.append({'query': 'query: ' + pair['question_vi'],
                         'positive': 'passage: ' + chunk['text']})
    return rows
