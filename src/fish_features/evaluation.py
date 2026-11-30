"""Automatic image-only calibration. Identity recovery is NOT semantic relevance."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import platform
import time
import cv2
import numpy as np
from .database import GROUPS
from .extractor import extract_array
from .retrieval import Index, fetch_records, fingerprint, read_profile

PROTOCOL = "image_only_robustness_positive_v2_1"
VARIANTS = ("jpeg_70", "resize_60", "brightness_90", "frame_85")


def weights(color, shape, texture):
    # Equal contributions inside each family; no species-tuned ratios.
    return {"hsv": color/3, "spatial_hsv": color/3, "color_moments": color/3,
            "geometry": shape/3, "fourier": shape/3, "contour_profile": shape/3,
            "glcm": texture/2, "ulbp": texture/2}


def candidate_profiles():
    return {f"c{c:02}_s{s:02}_t{10-c-s:02}": weights(c/10, s/10, (10-c-s)/10)
            for c in range(1, 9) for s in range(1, 10-c)}


def select_candidate(candidates, validation):
    def key(name):
        ws = candidates[name]
        families = (ws["hsv"]*3, ws["geometry"]*3, ws["glcm"]*2)
        return (validation[name]["objective"], -sum((w-1/3)**2 for w in families))
    return max(candidates, key=key)


def test_profiles(selected):
    return {"selected": selected, "balanced": weights(1/3, 1/3, 1/3),
            "color_priority": weights(.8, .1, .1), "shape_priority": weights(.1, .8, .1),
            "texture_priority": weights(.1, .1, .8)}


def split_records(records, per_split=120, seed=42):
    """Group exact pixel duplicates; split depends only on image content."""
    if per_split < 1:
        raise ValueError("per_split must be positive")
    unique = {}
    for r in sorted(records, key=lambda r: (r["pixel_sha256"], r["sha256"])):
        unique.setdefault(r["pixel_sha256"], r)
    rows = list(unique.values())
    if len(rows) < 12:
        raise ValueError("Can it nhat 12 anh khac pixel de danh gia")
    order = np.random.default_rng(seed).permutation(len(rows))
    size = min(per_split, len(rows)//2)
    return ([rows[int(i)] for i in order[:size]], [rows[int(i)] for i in order[size:2*size]])


def transform(image, name, threshold=245):
    h, w = image.shape[:2]
    if name == "jpeg_70":
        return cv2.imdecode(cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 70])[1], cv2.IMREAD_COLOR)
    if name == "resize_60":
        small = cv2.resize(image, (round(w*.6), round(h*.6)), interpolation=cv2.INTER_AREA)
        return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    if name == "brightness_90":
        result = image.copy()
        foreground = np.any(image < threshold, axis=2)
        result[foreground] = np.rint(image[foreground].astype(float)*.9).astype(np.uint8)
        return result
    if name == "frame_85":
        return cv2.warpAffine(image, np.array([[.85, 0, w*.075+5], [0, .85, h*.075-3]]),
                              (w, h), borderValue=(255, 255, 255))
    raise ValueError("Unknown transformation")


def automatic_metrics(scores, reference, source_mask):
    """Batched candidates: source recovery plus source-excluded neighbors."""
    if not np.any(source_mask) or np.count_nonzero(~source_mask) < 5:
        raise ValueError("Need the original source and at least five other gallery images")
    order = np.argsort(scores, axis=1, kind="stable")
    source_ranks = np.argmax(source_mask[order], axis=1)+1
    neighbors = np.argsort(np.where(source_mask[None, :], np.inf, scores), axis=1, kind="stable")[:, :5]
    original = np.argsort(np.where(source_mask[None, :], np.inf, reference), axis=1, kind="stable")[:, :5]
    overlap = (neighbors[:, :, None] == original[:, None, :]).any(axis=2).sum(axis=1)
    jaccard = overlap/(10-overlap)
    mrr = 1/source_ranks
    hit = (source_ranks <= 5).astype(float)
    return {"objective": .5*mrr + .25*hit + .25*jaccard, "source_mrr": mrr,
            "source_hit_at_1": (source_ranks == 1).astype(float),
            "source_hit_at_5": hit, "neighbor_jaccard_at_5": jaccard}


def assess(index, queries, candidates, images_root):
    names = list(candidates)
    matrix = np.asarray([[candidates[name][g] for g in GROUPS] for name in names])
    observations = {name: [] for name in names}
    root = Path(images_root).resolve()
    for position, q in enumerate(queries):
        source_mask = np.array([r["pixel_sha256"] == q["pixel_sha256"] for r in index.records])
        base, _ = index.distances(q)
        reference = matrix @ np.asarray([base[g] for g in GROUPS])
        path = (root/q["path"]).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Image path outside images root")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != q["sha256"]:
            raise ValueError("Source image changed; extract features again")
        image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("Cannot decode source image")
        for variant in VARIANTS:
            changed = transform(image, variant, index.config.white_threshold)
            record = extract_array(changed, changed.tobytes(), "query.png", index.config)
            ds, _ = index.distances(record)
            scores = matrix @ np.asarray([ds[g] for g in GROUPS])
            values = automatic_metrics(scores, reference, source_mask)
            for i, name in enumerate(names):
                observations[name].append({"source_pixel_sha256": q["pixel_sha256"], "variant": variant,
                                           **{k: float(v[i]) for k, v in values.items()}})
        if (position+1) % 20 == 0:
            print(f"Evaluated {position+1}/{len(queries)} sources", flush=True)
    keys = ("objective", "source_mrr", "source_hit_at_1", "source_hit_at_5", "neighbor_jaccard_at_5")
    summary = {name: {"source_queries": len(queries), "transformed_queries": len(values),
                     **{k: float(np.mean([v[k] for v in values])) for k in keys},
                     "by_transform": {variant: {k: float(np.mean([v[k] for v in values if v["variant"] == variant]))
                         for k in keys} for variant in VARIANTS}}
               for name, values in observations.items()}
    return summary, observations


def evaluate_legacy_robustness(output="outputs/evaluation", profile_path=None, images_root="data/images", per_split=120):
    start = time.perf_counter()
    profile = read_profile(profile_path)
    records, config = fetch_records(profile["feature_config_id"])
    if config.algorithm_version != "2.0.0":
        raise ValueError("Automatic calibration requires feature version 2.0.0")
    index = Index(records, config)
    calibration, test = split_records(records, per_split)
    candidates = candidate_profiles()
    validation, validation_details = assess(index, calibration, candidates, images_root)
    selected = select_candidate(candidates, validation)
    controls = test_profiles(candidates[selected])
    test_metrics, test_details = assess(index, test, controls, images_root)
    selected_profile = deepcopy(profile)
    selected_profile.update(version="retrieval-2.1.0", weights=candidates[selected])
    selected_profile["selection"] = {"method": PROTOCOL, "candidate": selected, "seed": 42,
        "objective": "0.50*source_MRR + 0.25*source_Hit@5 + 0.25*neighbor_Jaccard@5",
        "dataset_fingerprint": fingerprint(records, config.config_id), "candidate_count": len(candidates),
        "minimum_family_weight": .1}
    report = {"protocol": PROTOCOL, "seed": 42,
        "scope": "Synthetic identity recovery and neighborhood stability; not visual relevance accuracy",
        "runtime": {"python": platform.python_version(), "numpy": np.__version__, "opencv": cv2.__version__},
        "uses_species_or_filenames_as_labels": False,
        "split_counts": {"gallery": len(records), "calibration": len(calibration), "test": len(test)},
        "gallery_contains_original_sources": True, "source_sets_disjoint": True,
        "transforms": list(VARIANTS), "feature_config_id": config.config_id,
        "feature_config": config.as_dict(), "dataset_fingerprint": index.fingerprint,
        "selection_metric": selected_profile["selection"]["objective"], "candidate_weights": candidates,
        "validation": validation, "selected_candidate": selected, "selected_profile": selected_profile,
        "test": test_metrics, "gallery_normalizers": index.scalers,
        "seconds": round(time.perf_counter()-start, 3)}
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for name, value in {"summary.json": report, "selected_profile.json": selected_profile,
                        "splits.json": {"calibration": [r["pixel_sha256"] for r in calibration],
                                        "test": [r["pixel_sha256"] for r in test]},
                        "calibration_queries.json": validation_details, "test_queries.json": test_details}.items():
        (output/name).write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")
    return report


def activate_legacy_robustness(report):
    """Publish a completed report, then atomically replace the live profile."""
    from .retrieval import PROFILE_PATH
    root = Path(__file__).resolve().parents[2]
    target = root/"docs/task4_evaluation.json"
    target.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    selected = report["selected_profile"]
    lines = ["# Kết quả tự động phiên bản 2", "", "Protocol: `"+report["protocol"]+"`.", "",
             f"Cấu hình tốt nhất trong {len(report['candidate_weights'])} phương án có mỗi nhóm lớn tối thiểu 10% theo J trên tập hiệu chỉnh. Các số liệu đo độ bền trước biến đổi, chưa đo độ giống theo thị giác.", "",
             "Đã chọn: `"+report["selected_candidate"]+"`.", "",
             "Số ảnh gallery / nguồn hiệu chỉnh / nguồn test: "+str(report["split_counts"])+".", "",
             "| Đặc trưng | Trọng số |", "|---|---:|"]
    lines += [f"| {k} | {v:.8f} |" for k, v in selected["weights"].items()]
    lines += ["", "| Cấu hình trên test | Source Hit@1 | Source Hit@5 | Source MRR | Neighbor Jaccard@5 | J |",
              "|---|---:|---:|---:|---:|---:|"]
    for name, values in report["test"].items():
        lines.append("| "+name+" | "+" | ".join(f"{values[k]:.6f}" for k in
            ("source_hit_at_1", "source_hit_at_5", "source_mrr", "neighbor_jaccard_at_5", "objective"))+" |")
    best_test = max(report["test"], key=lambda name: report["test"][name]["objective"])
    if best_test != "selected":
        lines += ["", f"Trên test, `{best_test}` có J cao hơn cấu hình đã chọn. Vẫn giữ cấu hình thắng trên tập hiệu chỉnh; không dùng test để chọn lại trọng số.",
                  "Không kết luận cấu hình đã chọn tốt hơn mọi phương án trên dữ liệu chưa thấy."]
    (root/"docs/automatic-results.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    temporary = PROFILE_PATH.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report["selected_profile"], indent=2, allow_nan=False)+"\n", encoding="utf-8")
    temporary.replace(PROFILE_PATH)


def evaluate(output="outputs/dataset-balanced", profile_path=None, images_root=None, per_split=None):
    """Exhaustive dataset matching audit, without labels or synthetic queries."""
    start = time.perf_counter()
    profile = read_profile(profile_path)
    index = Index(*fetch_records(profile["feature_config_id"]))
    queries = []
    for i, row in enumerate(index.records):
        result = index.rank(row, profile)
        ranks = result["results"]
        assert len(ranks) == 5, "Dataset needs five nonidentical candidates per query"
        assert [r["distance"] for r in ranks] == sorted(r["distance"] for r in ranks)
        for r in ranks:
            assert np.isfinite(r["distance"]) and 0 <= r["distance"] <= 1
            assert np.isclose(sum(c["contribution"] for c in r["components"].values()), r["distance"])
            assert r["image_id"] != row["image_id"]
        queries.append({"image_id": row["image_id"], "excluded_identical": result["excluded_identical"],
                        "candidate_count": result["candidate_count"],
                        "top5": [{k: r[k] for k in ("image_id", "distance", "similarity")} for r in ranks]})
        if (i+1) % 100 == 0:
            print(f"Audited {i+1}/{len(index.records)} dataset queries", flush=True)
    report = {"protocol": "dataset_balanced_v3", "uses_species_or_filenames_as_labels": False,
              "scope": "Dataset matching consistency audit; no visual relevance accuracy labels",
              "gallery_count": len(index.records), "queries_checked": len(queries),
              "feature_config_id": profile["feature_config_id"], "dataset_fingerprint": index.fingerprint,
              "selected_profile": profile, "checks": {"five_results": True, "self_exclusion": True,
                "ascending_distance": True, "finite_distances": True, "contributions_sum_to_distance": True},
              "seconds": round(time.perf_counter()-start, 3)}
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for name, value in {"summary.json": report, "dataset_queries.json": queries,
                        "selected_profile.json": profile}.items():
        (output/name).write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")
    return report


def activate(report):
    from .retrieval import PROFILE_PATH
    root = Path(__file__).resolve().parents[2]
    (root/"docs/task4_evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    profile = report["selected_profile"]
    lines = ["# Kết quả so khớp dataset", "", "Màu sắc, hình dạng, kết cấu: mỗi nhóm 1/3.",
             "Đây là cấu hình cân bằng được đặt trước, không phải kết quả tối ưu bằng nhãn hoặc biến đổi ảnh.", "",
             f"Đã kiểm tra {report['queries_checked']} truy vấn trên {report['gallery_count']} ảnh.",
             "Kiểm tra: đủ 5 kết quả, loại ảnh trùng pixel nguồn, D tăng dần, số hữu hạn, tổng đóng góp bằng D.",
             "Không có nhãn relevance nên không báo cáo độ chính xác thị giác.", "",
             "| Đặc trưng | Trọng số |", "|---|---:|"]
    lines += [f"| {k} | {v:.8f} |" for k, v in profile["weights"].items()]
    (root/"docs/automatic-results.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    temporary = PROFILE_PATH.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(profile, indent=2)+"\n", encoding="utf-8")
    temporary.replace(PROFILE_PATH)
