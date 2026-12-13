from core import (
    BM25,
    bone_reason,
    citation_audit,
    make_chunks,
    rank_unique,
    unique_cases,
)


def test_diagnosis_not_incidental_symptoms():
    assert bone_reason({'final_diagnosis': 'Osteomyelitis'})
    assert bone_reason({'final_diagnosis': 'Stress fracture of the tibia'})
    assert not bone_reason({'final_diagnosis': 'Leukocytoclastic vasculitis',
                            'title': 'Joint pain and incidental osteoporosis'})
    assert not bone_reason({'final_diagnosis': 'Rheumatoid arthritis'})
    assert not bone_reason({'final_diagnosis': 'Catheter fracture'})
    assert not bone_reason({'final_diagnosis': 'Fracture of the catheter'})
    assert not bone_reason({'final_diagnosis': None})


def test_ambiguous_tumor_requires_bone_site():
    assert bone_reason({'final_diagnosis': 'Giant cell tumor', 'title': 'Tumor of the femur'})
    assert not bone_reason({'final_diagnosis': 'Giant cell tumor of tendon sheath'})
    assert not bone_reason({'final_diagnosis': 'Hemangioma', 'title': 'Liver lesion'})
    assert not bone_reason({'final_diagnosis': 'Ewing sarcoma', 'title': 'Ewing sarcoma of the kidney'})
    assert not bone_reason({'final_diagnosis': 'Osteosarcoma', 'title': 'Vertebral tumor in two cats'})
    assert not bone_reason({'final_diagnosis': 'aneurysmal bone cyst',
                            'title': 'Soft tissue aneurysmal bone cyst of thigh muscles'})
    assert not bone_reason({'final_diagnosis': 'Giant cell tumor of tendon sheath',
                            'title': 'Tumor of the patellar tendon sheath'})
    assert bone_reason({'final_diagnosis': 'Ewing sarcoma',
                        'title': 'Ewing sarcoma of frontal bone with soft tissue extension'})


def test_dedup_and_ranking():
    rows = [{'pmcid': 'PMC1'}, {'pmcid': 'PMC1'}, {'pmcid': 'PMC2'}]
    assert len(unique_cases(rows)) == 2
    chunks = [{'case_id': 'A'}, {'case_id': 'A'}, {'case_id': 'B'}]
    assert [s['case_id'] for s in rank_unique([.9, .8, .7], chunks, 2)] == ['A', 'B']


def test_citation_audit():
    assert citation_audit('Evidence [1], invented [9]', [{}])['invalid'] == [9]
    assert not citation_audit('No evidence', [{}])['has_citation']


def test_lexical_disease_names_and_empty_query():
    search = BM25(['Diagnosis osteoporosis with hip pain', 'Diagnosis osteopoikilosis with hip pain'])
    scores = search.scores('cases of bone disease showing diagnostic evidence of osteoporosis')
    assert scores[0] > scores[1]
    assert search.scores('') == [0.0, 0.0]


def test_chunks_keep_diagnosis_and_leave_reasoning_out():
    class Tokenizer:
        def encode(self, text, add_special_tokens=False):
            return text.split()

        def decode(self, tokens, skip_special_tokens=True):
            return ' '.join(tokens)

    row = {'pmcid': 'PMC1', 'title': 'Bone case', 'final_diagnosis': 'Osteomyelitis',
           'case_prompt': 'pain ' * 800, 'diagnostic_reasoning': 'DO_NOT_INDEX'}
    chunks = make_chunks([row, row], Tokenizer())
    assert len(chunks) == 3
    assert all('Diagnosis: Osteomyelitis' in c['text'] for c in chunks)
    assert all('DO_NOT_INDEX' not in c['text'] for c in chunks)
