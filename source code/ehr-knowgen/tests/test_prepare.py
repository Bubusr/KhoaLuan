import random

import pandas as pd

from data import read_records, require_disjoint
from prepare_mimic import prepare


def test_raw_cohort_window_patient_split_and_train_only_thresholds(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    subjects = [str(i) for i in range(100, 130)]
    ordered = sorted(subjects)
    random.Random(2019).shuffle(ordered)
    heldout = set(ordered[24:])

    def write(name, columns, rows):
        nested = raw / f"{name}.csv"
        nested.mkdir()
        pd.DataFrame(rows, columns=columns).to_csv(nested / f"{name}.csv", index=False)

    write("ADMISSIONS", ["SUBJECT_ID", "HADM_ID", "ADMITTIME"],
          [(s, s, "2100-01-01 00:00:00") for s in subjects])
    write("DIAGNOSES_ICD", ["HADM_ID", "ICD9_CODE"], [(s, "25002") for s in subjects])
    write("PROCEDURES_ICD", ["HADM_ID", "ICD9_CODE"], [(s, "0017") for s in subjects])
    notes = []
    for s in subjects:
        notes.extend([
            (s, "2100-01-01 01:00:00", "2100-01-01 02:00:00", "Nursing", "", "valid no fever"),
            (s, "2100-01-01 01:00:00", "2100-01-04 02:00:00", "Nursing", "", "late-store"),
            (s, "2100-01-04 01:00:00", "2100-01-04 02:00:00", "Nursing", "", "late-chart"),
            (s, "2100-01-01 01:00:00", "2100-01-01 02:00:00", "Discharge summary", "", "discharge-leak"),
            (s, "2100-01-01 01:00:00", "2100-01-01 02:00:00", "Nursing", "1", "error-note"),
        ])
    write("NOTEEVENTS", ["HADM_ID", "CHARTTIME", "STORETIME", "CATEGORY", "ISERROR", "TEXT"], notes)
    write("D_ITEMS", ["ITEMID", "LABEL"], [("1", "saline"), ("2", "invalid fluid")])
    write("INPUTEVENTS_CV", ["HADM_ID", "ITEMID", "CHARTTIME", "AMOUNT"],
          [(s, "1", "2100-01-01 03:00:00", "1") for s in subjects] +
          [(s, "2", "2100-01-01 03:00:00", "0") for s in subjects])
    write("INPUTEVENTS_MV", ["HADM_ID", "ITEMID", "STARTTIME", "AMOUNT", "STATUSDESCRIPTION"],
          [(s, "2", "2100-01-01 03:00:00", "1", "Rewritten") for s in subjects])
    write("D_LABITEMS", ["ITEMID", "LABEL"], [("7", "glucose")])
    write("LABEVENTS", ["HADM_ID", "ITEMID", "CHARTTIME", "VALUENUM", "VALUEUOM"],
          [(s, "7", "2100-01-01 03:00:00", "9999" if s in heldout else "10", "mg/dL")
           for s in subjects])
    output = tmp_path / "prepared"
    manifest = prepare(raw, output, max_admissions=30, minimum_lab_values=2)
    train, validation, test = [read_records(output / f"{s}.jsonl")
                               for s in ("train", "validation", "test")]
    require_disjoint(train, validation, test)
    assert [len(s) for s in (train, validation, test)] == [24, 3, 3]
    assert manifest["lab_thresholds"] == [{"itemid": "7", "unit": "mg/dL", "lower": 10.0, "upper": 10.0}]
    assert all(r["notes"] == "valid no fever" and r["events"] == "saline"
               and len(r["labels"]) == 2 for r in train + validation + test)
    assert all(r["labs"] == "normal glucose (mg/dL)" for r in train)
    assert all(r["labs"] == "high glucose (mg/dL)" for r in validation + test)
