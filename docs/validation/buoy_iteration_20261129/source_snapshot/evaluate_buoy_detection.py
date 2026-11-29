"""Compare frozen project YOLO11n and pretrained YOLO-World on captured frames."""
import argparse
import csv
import hashlib
import json
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from semantic_detector import Detector


ROOT = Path(__file__).resolve().parents[1]
PROMPTS = {
    'world_nouns': {'buoy': 'buoy', 'pipe': 'pipe', 'box': 'box', 'bottle': 'bottle'},
    'world_descriptive': {
        'a floating buoy': 'buoy', 'a mooring buoy': 'buoy',
        'a fishing float': 'buoy', 'a pipe': 'pipe',
        'a box': 'box', 'a bottle': 'bottle',
    },
}


def overlap(a, b):
    a, b = np.asarray(a), np.asarray(b)
    area = np.maximum(0, np.minimum(a[2:], b[2:])-np.maximum(a[:2], b[:2])).prod()
    return float(area / max(1e-9, np.prod(a[2:]-a[:2])+np.prod(b[2:]-b[:2])-area))


def match(predictions, objects, semantic=True):
    used = set()
    matches = []
    for pred in sorted(predictions, key=lambda p: p['score'], reverse=True):
        options = [(overlap(pred['bbox'], obj['bbox']), i) for i, obj in enumerate(objects)
                   if i not in used and (not semantic or pred['category'] == obj['category'])]
        score, index = max(options, default=(0., -1))
        if score >= .5:
            used.add(index)
            matches.append((pred, objects[index]))
    return matches


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def annotate(rgb, boxes, truth=False):
    canvas = rgb.copy()
    for box in boxes:
        x0, y0, x1, y1 = map(round, box['bbox'])
        color = (40, 220, 80) if truth else (255, 185, 30)
        label = box.get('id', box['category']) if truth else f"{box['category']} {box['score']:.2f}"
        cv2.rectangle(canvas, (x0, y0), (x1, y1), color, 2)
        cv2.putText(canvas, label, (x0, max(14, y0-5)), cv2.FONT_HERSHEY_SIMPLEX, .42, color, 1)
    return canvas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--captures', type=Path, nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--world-model', type=Path, default=ROOT/'logs/buoy_models/yolov8s-worldv2.pt')
    parser.add_argument('--project-model', type=Path, default=ROOT/'artifacts/detectors/hardening_20261116/best.onnx')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    import torch
    import ultralytics
    from ultralytics import YOLOWorld

    cv2.setNumThreads(1)
    torch.set_num_threads(2)
    frames = []
    for capture in args.captures:
        metadata = json.loads((capture/'annotations.json').read_text())
        for channel in ('underwater', 'reference'):
            for frame in metadata['frames']:
                frames.append({**frame, 'capture': capture.name, 'channel': channel,
                               'path': str(capture/channel/(frame['view']+'.png'))})
    project = Detector(args.project_model, confidence=.05)
    records = []
    for model_name in ('project_yolo11n', *PROMPTS):
        if model_name != 'project_yolo11n':
            world = YOLOWorld(str(args.world_model))
            world.set_classes(list(PROMPTS[model_name]))
        for index, frame in enumerate(frames):
            rgb = cv2.cvtColor(cv2.imread(frame['path']), cv2.COLOR_BGR2RGB)

            def infer():
                if model_name == 'project_yolo11n':
                    return [{'category': d['category'], 'score': d['detector_score'], 'bbox': d['bbox']}
                            for d in project.predict(rgb)]
                result = world.predict(source=rgb[:, :, ::-1].copy(), conf=.05,
                                       iou=.45, imgsz=640, rect=False,
                                       device='cpu', verbose=False)[0]
                predictions = []
                for box, cls, score in zip(result.boxes.xyxy.tolist(), result.boxes.cls.tolist(),
                                           result.boxes.conf.tolist()):
                    text = result.names[int(cls)]
                    predictions.append({'category': PROMPTS[model_name][text], 'prompt': text,
                                        'score': score, 'bbox': box})
                return predictions

            if index == 0:
                infer()
            start = time.perf_counter()
            predictions = infer()
            elapsed = (time.perf_counter()-start)*1000
            records.append({**frame, 'model': model_name, 'predictions': predictions, 'inference_ms': elapsed})
        print('INFERENCE_COMPLETE', model_name, len(frames), flush=True)
    (args.output/'predictions.json').write_text(json.dumps(records, indent=2)+'\n')
    metrics = []
    for capture in args.captures:
        for channel in ('underwater', 'reference'):
            for model in ('project_yolo11n', *PROMPTS):
                subset = [r for r in records if r['capture'] == capture.name and
                          r['channel'] == channel and r['model'] == model]
                for confidence in (.1, .25, .45):
                    for category in ('buoy', 'pipe', 'box', 'bottle'):
                        gt = tp = fp = localized = wrong_label = negative_fp = 0
                        distances = Counter()
                        detected_distances = Counter()
                        for record in subset:
                            predictions = [d for d in record['predictions'] if d['score'] >= confidence]
                            objects = [o for o in record['objects'] if o['category'] == category]
                            semantic = match(predictions, record['objects'])
                            geometry = match(predictions, record['objects'], semantic=False)
                            gt += len(objects)
                            tp += sum(o['category'] == category for _, o in semantic)
                            fp += sum(d['category'] == category for d in predictions)-sum(
                                o['category'] == category for _, o in semantic)
                            localized += sum(o['category'] == category for _, o in geometry)
                            wrong_label += sum(o['category'] == category and d['category'] != category
                                               for d, o in geometry)
                            if not record['buoys_present']:
                                negative_fp += sum(d['category'] == category for d in predictions)
                            distances[record['nominal_distance_m']] += len(objects)
                            detected_distances[record['nominal_distance_m']] += sum(
                                o['category'] == category for _, o in semantic)
                        metrics.append({
                            'capture': capture.name, 'channel': channel, 'model': model,
                            'confidence': confidence, 'category': category, 'frames': len(subset),
                            'ground_truth': gt, 'tp': tp, 'fp': fp, 'fn': gt-tp,
                            'precision': tp/(tp+fp) if tp+fp else None,
                            'recall': tp/gt if gt else None, 'localized_ignoring_class': localized,
                            'localized_wrong_class': wrong_label, 'negative_frame_predictions': negative_fp,
                            'detected_by_distance': dict(detected_distances),
                            'gt_by_distance': dict(distances),
                            'median_cpu_ms': float(np.median([r['inference_ms'] for r in subset])),
                        })
    (args.output/'metrics.json').write_text(json.dumps(metrics, indent=2)+'\n')
    with (args.output/'metrics.csv').open('w') as f:
        writer = csv.DictWriter(f, fieldnames=list(metrics[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(metrics)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    for capture in args.captures:
        views = ['targets_level_1m', 'targets_level_2m', 'targets_upward_3m', 'negative_level_2m']
        fig, axes = plt.subplots(len(views), 4, figsize=(17, 10))
        for row, view in enumerate(views):
            frame = next(r for r in records if r['capture'] == capture.name and
                         r['channel'] == 'underwater' and r['view'] == view)
            rgb = cv2.cvtColor(cv2.imread(frame['path']), cv2.COLOR_BGR2RGB)
            axes[row, 0].imshow(annotate(rgb, frame['objects'], truth=True))
            axes[row, 0].set_title(view+' / GT', fontsize=9)
            for col, model in enumerate(('project_yolo11n', *PROMPTS), 1):
                record = next(r for r in records if r['capture'] == capture.name and
                              r['channel'] == 'underwater' and r['view'] == view and r['model'] == model)
                predictions = [p for p in record['predictions'] if p['score'] >= .25]
                axes[row, col].imshow(annotate(rgb, predictions))
                axes[row, col].set_title(model+' / conf .25', fontsize=9)
        for ax in axes.flat:
            ax.axis('off')
        fig.tight_layout()
        fig.savefig(args.output/(capture.name+'_comparison.png'), dpi=140)
        plt.close(fig)
    sources = [args.world_model, args.project_model, Path(__file__),
               *[p/'annotations.json' for p in args.captures],
               *[Path(f['path']) for f in frames]]
    (args.output/'sources.json').write_text(json.dumps({
        'sha256': {str(p): sha256(p) for p in sources},
        'torch': torch.__version__, 'ultralytics': ultralytics.__version__,
        'prompts': PROMPTS, 'device': 'cpu', 'threads': 2, 'imgsz': 640,
        'minimum_inference_confidence': .05, 'nms_iou': .45, 'matching_iou': .5,
        'world_weight_source': 'https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8s-worldv2.pt',
    }, indent=2)+'\n')
    for row in metrics:
        if row['channel'] == 'underwater' and row['confidence'] == .25:
            print(row['capture'], row['model'], row['category'], row['tp'], '/', row['ground_truth'], 'fp', row['fp'], flush=True)


if __name__ == '__main__':
    main()
