import json

import pytest

from retriever_data import (
    build_training_rows,
    distinct_source_ranking,
    parse_generated_question,
    retrieval_metrics,
    source_splits,
)


def test_source_split_keeps_duplicate_presentations_together_and_is_deterministic():
    cases = [{'case_id': f'PMC{i}', 'case_prompt': f'Patient clinical presentation {i}'} for i in range(40)]
    cases.append({'case_id': 'duplicate-source', 'case_prompt': cases[0]['case_prompt'].upper()})
    a = source_splits(cases)
    assert a == source_splits(list(reversed(cases)))
    assert a['duplicate-source'] == a['PMC0']
    assert set(a.values()) == {'fit', 'dev', 'test'}
    for left in ('fit', 'dev', 'test'):
        for right in ('fit', 'dev', 'test'):
            if left != right:
                assert not ({k for k, v in a.items() if v == left} & {k for k, v in a.items() if v == right})


def test_generated_query_validation_rejects_leaks_and_non_vietnamese():
    question = 'Bệnh nhân nam đau gót chân kéo dài hai tuần, không chịu lực được, cần tìm ca tương tự nào?'
    assert parse_generated_question(json.dumps({'question_vi': question})) == question
    with pytest.raises(ValueError, match='identifier'):
        parse_generated_question(json.dumps({'question_vi': question + ' PMC1234'}))
    with pytest.raises(ValueError, match='Vietnamese'):
        parse_generated_question(json.dumps({'question_vi': 'Find a medical case about progressive pain in the femur.'}))
    with pytest.raises(ValueError):
        parse_generated_question('not JSON')


def test_source_level_ranking_does_not_count_duplicate_chunks_as_extra_hits():
    chunks = [{'case_id': 'A'}, {'case_id': 'A'}, {'case_id': 'B'}]
    ranking = distinct_source_ranking([.9, .8, .7], chunks)
    assert ranking == ['A', 'B']
    metrics = retrieval_metrics([ranking, ranking], ['A', 'B'])
    assert metrics['recall_at_1'] == .5
    assert metrics['recall_at_5'] == 1
    assert metrics['mrr_at_10'] == .75


def test_training_rows_never_include_dev_or_test_pairs():
    chunks = [{'chunk_id': f'{k}:0', 'case_id': k, 'text': k} for k in ['A', 'B', 'C']]
    pairs = [{'case_id': k, 'chunk_id': f'{k}:0', 'question_vi': k} for k in ['A', 'B', 'C']]
    rows = build_training_rows(pairs, chunks, {'A': 'fit', 'B': 'dev', 'C': 'test'}, 'fit')
    assert rows == [{'query': 'query: A', 'positive': 'passage: A'}]
    pairs[0]['chunk_id'] = 'B:0'
    with pytest.raises(ValueError, match='different source'):
        build_training_rows(pairs, chunks, {'A': 'fit', 'B': 'dev', 'C': 'test'}, 'fit')
