"""GPU fine-tuning for a Vietnamese-to-English bone-case retriever on Kaggle."""

import gc
import hashlib
import importlib.metadata
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from datasets import Dataset, load_dataset
from sentence_transformers import (
    SentenceTransformer,
    SentenceTransformerTrainer,
    SentenceTransformerTrainingArguments,
)
from sentence_transformers.evaluation import SentenceEvaluator
from sentence_transformers.losses import CachedMultipleNegativesRankingLoss
from sentence_transformers.training_args import BatchSamplers
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    BitsAndBytesConfig,
    set_seed,
)

from core import (
    DATASET_ID,
    DATASET_REVISION,
    bone_reason,
    case_id,
    citation_audit,
    make_chunks,
    rank_unique,
    unique_cases,
)
from retriever_data import (
    build_training_rows,
    distinct_source_ranking,
    parse_generated_question,
    retrieval_metrics,
    source_splits,
)

BASE_MODEL = 'intfloat/multilingual-e5-base'
BASE_REVISION = 'd128750597153bb5987e10b1c3493a34e5a4502a'
TEACHER_MODEL = 'Qwen/Qwen2.5-7B-Instruct'
TEACHER_REVISION = 'a09a35458c702b33eeacc393d103063234e8bc28'
WORK = Path('/kaggle/working/bone-retriever')
SEED = 42
EPOCHS = 5
LEARNING_RATE = 1e-5


def save_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def release_gpu():
    gc.collect()
    torch.cuda.empty_cache()


def prepare(token=None):
    WORK.mkdir(parents=True, exist_ok=True)
    set_seed(SEED)
    if not torch.cuda.is_available():
        raise RuntimeError('Enable Kaggle GPU and Internet')
    print('GPU:', torch.cuda.get_device_name(0), flush=True)
    raw = load_dataset(DATASET_ID, split='train', revision=DATASET_REVISION, token=token)
    required = {'pmcid', 'title', 'final_diagnosis', 'case_prompt', 'article_link'}
    if not required.issubset(raw.column_names):
        raise ValueError(f'Missing columns: {required - set(raw.column_names)}')
    cases, audit = [], []
    for row in raw:
        reason = bone_reason(row)
        accepted = bool(reason) and bool(str(row.get('case_prompt') or '').strip())
        audit.append({'case_id': case_id(row), 'title': row['title'],
                      'final_diagnosis': row['final_diagnosis'], 'accepted': accepted, 'rule': reason})
        if accepted:
            cases.append({key: row[key] for key in required})
    cases = unique_cases(cases)
    assignments = source_splits(cases, SEED)
    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL, revision=BASE_REVISION, token=token)
    chunks = make_chunks(cases, tokenizer)
    assert max(len(tokenizer.encode('passage: ' + c['text'])) for c in chunks) <= 512
    pd.DataFrame(audit).to_csv(WORK / 'filter_audit.csv', index=False)
    save_json(WORK / 'cases.json', cases)
    save_json(WORK / 'chunks.json', chunks)
    save_json(WORK / 'source_splits.json', assignments)
    print('Cases:', len(cases), 'chunks:', len(chunks), 'splits:', dict(Counter(assignments.values())), flush=True)
    return cases, chunks, assignments


def load_teacher(token=None):
    tokenizer = AutoTokenizer.from_pretrained(TEACHER_MODEL, revision=TEACHER_REVISION,
                                             token=token, padding_side='left')
    tokenizer.pad_token = tokenizer.eos_token
    teacher = AutoModelForCausalLM.from_pretrained(
        TEACHER_MODEL, revision=TEACHER_REVISION, token=token, device_map={'': 0},
        torch_dtype=torch.float16, attn_implementation='sdpa',
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4',
            bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.float16),
    )
    teacher.eval()
    return teacher, tokenizer


QUESTION_SYSTEM = '''Create ONE Vietnamese search question to retrieve the specific medical case below.
Use two concrete clinical details actually in the case, such as age, anatomical location,
symptom duration, or an imaging finding. Ask about this clinical presentation.
Keep the question to 25-45 Vietnamese words. Use accurate medical terminology.
Do not mention the article title, PMCID, authors, source number, URL or the phrase "in the source".
Do not copy a sentence verbatim or invent clinical details. Do not answer the question.
Return ONLY a JSON object with exactly one key: {"question_vi": "..."}.'''


@torch.inference_mode()
def teacher_batch(teacher, tokenizer, chunks):
    prompts = [tokenizer.apply_chat_template([
        {'role': 'system', 'content': QUESTION_SYSTEM},
        {'role': 'user', 'content': chunk['text']},
    ], tokenize=False, add_generation_prompt=True) for chunk in chunks]
    inputs = tokenizer(prompts, return_tensors='pt', padding=True, add_special_tokens=False).to('cuda:0')
    outputs = teacher.generate(**inputs, do_sample=False, max_new_tokens=180,
                               pad_token_id=tokenizer.eos_token_id)
    return tokenizer.batch_decode(outputs[:, inputs['input_ids'].shape[1]:], skip_special_tokens=True)


def generate_pairs(chunks, assignments, token=None, batch_size=8):
    """Use only a case's first chunk, then link generated question back to that source."""
    primary: dict[str, dict] = {}
    for chunk in chunks:
        primary.setdefault(chunk['case_id'], chunk)
    metadata = {
        'dataset_revision': DATASET_REVISION, 'teacher_revision': TEACHER_REVISION,
        'prompt': QUESTION_SYSTEM,
        'input_sha256': hashlib.sha256(json.dumps(list(primary.values()), sort_keys=True).encode()).hexdigest(),
    }
    meta_path = WORK / 'query_generation_manifest.json'
    pair_path = WORK / 'synthetic_queries.jsonl'
    pairs = []
    if pair_path.exists():
        if not meta_path.exists() or json.loads(meta_path.read_text()) != metadata:
            raise ValueError('Query cache metadata mismatch; use a fresh output directory')
        pairs = [json.loads(line) for line in pair_path.read_text(encoding='utf-8').splitlines() if line]
    save_json(meta_path, metadata)
    done = {pair['case_id'] for pair in pairs}
    pending = [chunk for key, chunk in primary.items() if key not in done]
    if pending:
        teacher, tokenizer = load_teacher(token)
        try:
            for attempt in range(2):
                failed = []
                for start in range(0, len(pending), batch_size):
                    batch = pending[start:start + batch_size]
                    texts = teacher_batch(teacher, tokenizer, batch)
                    for chunk, text in zip(batch, texts):
                        try:
                            question = parse_generated_question(text)
                        except (ValueError, TypeError, json.JSONDecodeError) as error:
                            with (WORK / 'query_generation_errors.jsonl').open('a', encoding='utf-8') as stream:
                                stream.write(json.dumps({'case_id': chunk['case_id'], 'attempt': attempt,
                                                        'error': str(error), 'output': text}, ensure_ascii=False) + '\n')
                            failed.append(chunk)
                            continue
                        pair = {'case_id': chunk['case_id'], 'chunk_id': chunk['chunk_id'],
                                'split': assignments[chunk['case_id']], 'question_vi': question,
                                'label_type': 'synthetic_source_recovery'}
                        pairs.append(pair)
                        with pair_path.open('a', encoding='utf-8') as stream:
                            stream.write(json.dumps(pair, ensure_ascii=False) + '\n')
                    print('Vietnamese queries:', len(pairs), '/', len(primary), flush=True)
                pending = failed
                if not pending:
                    break
        finally:
            del teacher, tokenizer
            release_gpu()
    # Exact duplicate questions have ambiguous source relevance: drop all copies.
    counts = Counter(' '.join(pair['question_vi'].lower().split()) for pair in pairs)
    pairs = [p for p in pairs if counts[' '.join(p['question_vi'].lower().split())] == 1]
    coverage = Counter(pair['split'] for pair in pairs)
    for split, minimum in (('fit', 100), ('dev', 10), ('test', 10)):
        if coverage[split] < minimum:
            raise ValueError(f'Too few usable {split} questions: {coverage[split]}')
    if 5 * len(pairs) < 4 * len(primary):
        raise ValueError('Less than 80% query-generation coverage; inspect teacher errors')
    save_json(WORK / 'usable_pairs.json', pairs)
    print('Usable weak labels:', dict(coverage), flush=True)
    return pairs


def evaluate_retrieval(model, pairs, chunks):
    passages = model.encode(['passage: ' + c['text'] for c in chunks], batch_size=16,
                            normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
    queries = model.encode(['query: ' + p['question_vi'] for p in pairs], batch_size=16,
                           normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
    scores = queries @ passages.T
    rankings = [distinct_source_ranking(row, chunks) for row in scores]
    return retrieval_metrics(rankings, [p['case_id'] for p in pairs])


class SourceEvaluator(SentenceEvaluator):
    def __init__(self, pairs, chunks):
        super().__init__()
        self.pairs = pairs
        self.chunks = chunks
        self.primary_metric = 'dev_mrr_at_10'
        self.greater_is_better = True

    def __call__(self, model, output_path=None, epoch=-1, steps=-1):
        metrics = evaluate_retrieval(model, self.pairs, self.chunks)
        result = {'dev_' + key: value for key, value in metrics.items()}
        with (WORK / 'validation_history.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'epoch': epoch, 'steps': steps, **result}) + '\n')
        print('Validation retrieval:', result, flush=True)
        return result


def parameter_digest(model):
    name, param = next((name, param) for name, param in model.named_parameters()
                       if name.endswith('attention.self.query.weight'))
    value = param.detach().cpu().float().contiguous().numpy().tobytes()
    return {'parameter': name, 'sha256': hashlib.sha256(value).hexdigest()}


def train(pairs, chunks, assignments, token=None):
    set_seed(SEED)
    model = SentenceTransformer(BASE_MODEL, revision=BASE_REVISION, token=token, device='cuda:0',
                                model_kwargs={'attn_implementation': 'sdpa'})
    model.max_seq_length = 512
    dev = [p for p in pairs if p['split'] == 'dev']
    heldout = [p for p in pairs if p['split'] == 'test']
    # Baseline test is recorded for paired comparison only, never used to select a checkpoint.
    baseline = {'dev': evaluate_retrieval(model, dev, chunks),
                'test': evaluate_retrieval(model, heldout, chunks)}
    save_json(WORK / 'baseline_metrics.json', baseline)
    before = parameter_digest(model)
    fit_dataset = Dataset.from_list(build_training_rows(pairs, chunks, assignments, 'fit'))
    dev_dataset = Dataset.from_list(build_training_rows(pairs, chunks, assignments, 'dev'))
    save_json(WORK / 'fit_pairs.json', fit_dataset.to_list())
    evaluator = SourceEvaluator(dev, chunks)
    args = SentenceTransformerTrainingArguments(
        output_dir=str(WORK / 'checkpoints'), num_train_epochs=EPOCHS,
        per_device_train_batch_size=32, per_device_eval_batch_size=16,
        learning_rate=LEARNING_RATE, warmup_ratio=.1, weight_decay=.01,
        fp16=True, bf16=False, batch_sampler=BatchSamplers.NO_DUPLICATES,
        eval_strategy='epoch', save_strategy='epoch', save_total_limit=1,
        save_only_model=True, load_best_model_at_end=True,
        metric_for_best_model=evaluator.primary_metric, greater_is_better=True,
        logging_steps=1, logging_first_step=True, report_to=[], seed=SEED,
        dataloader_num_workers=0, dataloader_pin_memory=True,
    )
    loss = CachedMultipleNegativesRankingLoss(model, mini_batch_size=2, scale=20)
    trainer = SentenceTransformerTrainer(model=model, args=args, train_dataset=fit_dataset,
                                         eval_dataset=dev_dataset, loss=loss, evaluator=evaluator)
    train_result = trainer.train()
    after = parameter_digest(model)
    if trainer.state.global_step <= 0 or before['sha256'] == after['sha256']:
        raise RuntimeError('No verified parameter update')
    model.save_pretrained(str(WORK / 'trained-retriever'))
    # Reload exported model; evaluate and index the exact artifact supplied to RAG.
    model.to('cpu')
    del trainer, model, loss
    release_gpu()
    model = SentenceTransformer(str(WORK / 'trained-retriever'), device='cuda:0')
    trained = {'dev': evaluate_retrieval(model, dev, chunks),
               'test': evaluate_retrieval(model, heldout, chunks)}
    report = {
        'baseline': baseline, 'trained': trained,
        'test_delta': {key: trained['test'][key] - baseline['test'][key] for key in trained['test']},
        'selection': 'highest validation source MRR@10 among 5 training epochs; test not used for selection',
        'global_steps': int(train_result.global_step), 'train_metrics': train_result.metrics,
        'parameter_before': before, 'parameter_after': after,
        'weak_supervision': True,
        'evaluation_scope': 'synthetic Vietnamese query to original source article recovery; not clinical QA accuracy',
    }
    save_json(WORK / 'retrieval_comparison.json', report)
    vectors = model.encode(['passage: ' + c['text'] for c in chunks], batch_size=16,
                           normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=True)
    vectors = np.asarray(vectors, dtype=np.float32)
    assert np.isfinite(vectors).all() and vectors.shape[0] == len(chunks)
    np.save(WORK / 'trained_embeddings.npy', vectors)
    model.to('cpu')
    release_gpu()
    manifest = {
        'dataset': DATASET_ID, 'dataset_revision': DATASET_REVISION, 'upstream_split': 'train',
        'base_model': BASE_MODEL, 'base_revision': BASE_REVISION,
        'teacher_model': TEACHER_MODEL, 'teacher_revision': TEACHER_REVISION,
        'training': {'epochs': EPOCHS, 'learning_rate': LEARNING_RATE, 'seed': SEED,
                     'loss': 'CachedMultipleNegativesRankingLoss', 'batch_size': 32, 'mini_batch_size': 2},
        'source_counts': dict(Counter(assignments.values())),
        'query_counts': dict(Counter(p['split'] for p in pairs)), 'chunks': len(chunks),
        'rag_embedder': 'trained-retriever', 'inference_query_translation': False,
        'packages': {name: importlib.metadata.version(name) for name in
                     ['torch', 'transformers', 'datasets', 'sentence-transformers', 'accelerate', 'bitsandbytes']},
    }
    save_json(WORK / 'training_manifest.json', manifest)
    print('Retrieval comparison:', json.dumps(report, ensure_ascii=False), flush=True)
    return model, vectors, report


def search(question, model, vectors, chunks, top_k=4):
    if not isinstance(question, str) or not question.strip():
        raise ValueError('Nhập câu hỏi không rỗng')
    query = model.encode(['query: ' + question], normalize_embeddings=True, convert_to_numpy=True,
                         show_progress_bar=False)
    return rank_unique(vectors @ query[0], chunks, top_k)


def answer(question, retriever, vectors, chunks, cases, llm, tokenizer):
    sources = search(question, retriever, vectors, chunks)
    case_map = {case['case_id']: case for case in cases}
    system = '''Bạn là trợ lý nghiên cứu bệnh xương. Chỉ trả lời bằng thông tin trong nguồn.
Mỗi ý phải chỉ rõ nguồn [1], [2]. Không trộn chi tiết giữa các ca.
Nếu một dấu hiệu không có trong nguồn, nói không đủ dữ kiện. Không tự thêm xét nghiệm.
Giữ thuật ngữ y khoa tiếng Anh trong ngoặc nếu không chắc cách dịch.
Không chẩn đoán cho người hỏi, không đưa liều thuốc. Trả lời ngắn gọn tiếng Việt.
Với câu ngoài bệnh xương, chỉ nói câu hỏi ngoài phạm vi kho dữ liệu.'''
    # Give full case presentation to the LLM, while embeddings remain token-sized chunks.
    while sources:
        blocks = []
        for i, source in enumerate(sources, 1):
            case = case_map[source['case_id']]
            blocks.append(f"[{i}] {case['title']}\nDiagnosis: {case['final_diagnosis']}\n{case['case_prompt']}")
        messages = [{'role': 'system', 'content': system},
                    {'role': 'user', 'content': '\n\n'.join(blocks) + '\n\nCâu hỏi: ' + question}]
        text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(text, return_tensors='pt', add_special_tokens=False)
        if inputs['input_ids'].shape[1] <= 4096:
            break
        sources.pop()
    if not sources:
        raise ValueError('Câu hỏi vượt ngân sách context')
    inputs = inputs.to('cuda:0')
    with torch.inference_mode():
        output = llm.generate(**inputs, max_new_tokens=512, do_sample=False,
                              pad_token_id=tokenizer.eos_token_id)
    text = tokenizer.decode(output[0, inputs['input_ids'].shape[1]:], skip_special_tokens=True)
    return {'question': question, 'answer': text, 'sources': sources,
            'citation_audit': citation_audit(text, sources),
            'query_translation': False, 'retriever': 'trained-retriever'}
