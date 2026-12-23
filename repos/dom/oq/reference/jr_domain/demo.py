"""Made-up demo data for trying the JR Anchored toolkit: an atrial-fibrillation detector on three ECG cart models.

Nothing in it is real. It is built so that every tool has something to find:

  - cart model C is used only at site 3 (the profiler finds that they coincide);
  - on cart model B the scores are shifted, so the frozen threshold misses AF there (subgroup report);
  - the domain check passes cart model B, where the model fails (silent failure), and refuses most of cart model C;
  - the calibration set has enough AF patients for a certified threshold.

    python -m jr_domain.demo OUT_DIR      -> OUT_DIR/demo_ecg_predictions.csv, demo_train_ids.csv
"""
from __future__ import annotations

import csv
import math
import random
import sys
from pathlib import Path

PREDICTIONS = "demo_ecg_predictions.csv"
TRAIN_IDS = "demo_train_ids.csv"


def rows(seed: int = 7) -> list[dict]:
    rnd = random.Random(seed)
    out = []
    plan = [  # cart, site, role, records, AF share, score scale, distance shift
        ("A", "1", "calibration", 900, 0.12, 1.0, 0.0),
        ("A", "1", "test", 700, 0.10, 1.0, 0.0),
        ("A", "2", "test", 700, 0.10, 1.0, 0.0),
        ("B", "1", "test", 500, 0.10, 0.35, 0.1),
        ("B", "2", "test", 500, 0.10, 0.35, 0.1),
        ("C", "3", "test", 400, 0.10, 1.0, 2.5),
    ]
    pid = 0
    for cart, site, role, n, af_share, scale, shift in plan:
        for _ in range(n):
            pid += 1
            af = rnd.random() < af_share
            age = max(18, min(95, int(rnd.gauss(68 if af else 58, 13))))
            # a logistic score: AF records high, others low, with some overlap
            z = rnd.gauss(2.6, 1.3) if af else rnd.gauss(-3.0, 1.3)
            score = 1 / (1 + math.exp(-z)) * scale
            if cart == "C" and rnd.random() < 0.25:          # an unfamiliar cart: some scores are noise
                score = rnd.random()
            dist = abs(rnd.gauss(1.0 + shift, 0.45))
            out.append({"ecg_id": f"E{pid:05d}", "patient_id": f"P{pid:05d}", "cart_model": cart, "site": site,
                        "age": age, "sex": rnd.choice(["female", "male"]), "role": role, "af": int(af),
                        "af_score": f"{score:.4f}", "domain_distance": f"{dist:.3f}"})
    return out


def write(out_dir: str | Path) -> tuple[Path, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data = rows()
    p = out_dir / PREDICTIONS
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)
    # a training table that, by mistake, shares 6 patients with the test data
    rnd = random.Random(11)
    test_ids = [r["patient_id"] for r in data if r["role"] == "test"]
    ids = [f"T{i:05d}" for i in range(3000)] + rnd.sample(test_ids, 6)
    t = out_dir / TRAIN_IDS
    with open(t, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["patient_id"])
        w.writerows([i] for i in ids)
    return p, t


if __name__ == "__main__":
    for f in write(sys.argv[1] if len(sys.argv) > 1 else "."):
        print("written", f)
