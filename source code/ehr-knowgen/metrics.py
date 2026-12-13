"""Exact delimited label matching; never match disease-name substrings."""
import re


def parse_prediction(text: str, catalog: list[str]) -> tuple[set[str], list[str]]:
    normalized = {re.sub(r"\s+", " ", name.lower()).strip(): name for name in catalog}
    matched, unknown = set(), []
    for fragment in text.split(";"):
        value = re.sub(r"\s+", " ", fragment.lower()).strip()
        if not value:
            continue
        if value in normalized:
            matched.add(normalized[value])
        else:
            unknown.append(fragment.strip())
    return matched, unknown


def evaluate_sets(truth: list[set[str]], predictions: list[set[str]], catalog: list[str]):
    if not truth or len(truth) != len(predictions):
        raise ValueError("Nonempty equal-sized truth and prediction lists required")
    if any((s - set(catalog)) for s in truth + predictions):
        raise ValueError("Unknown labels")
    def scores(tp, fp, fn):
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0
        return precision, recall, f1
    counts = []
    for label in catalog:
        tp = sum(label in t and label in p for t, p in zip(truth, predictions))
        fp = sum(label not in t and label in p for t, p in zip(truth, predictions))
        fn = sum(label in t and label not in p for t, p in zip(truth, predictions))
        counts.append((tp, fp, fn))
    micro = scores(*(sum(c[i] for c in counts) for i in range(3)))
    per_label = [scores(*c) for c in counts]
    macro = [sum(s[i] for s in per_label) / len(catalog) for i in range(3)]
    result = {f"{average}_{key}": value for average, values in (("micro", micro), ("macro", macro))
              for key, value in zip(("precision", "recall", "f1"), values)}
    result["subset_accuracy"] = sum(t == p for t, p in zip(truth, predictions)) / len(truth)
    return result
