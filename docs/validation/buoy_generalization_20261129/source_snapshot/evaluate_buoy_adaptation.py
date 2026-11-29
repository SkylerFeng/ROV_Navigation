"""Evaluate frozen and adapted detectors on layout-held-out raw underwater images."""
import argparse
import hashlib
import json
import time
from pathlib import Path

import cv2
import numpy as np
from evaluate_buoy_detection import annotate, match, overlap
from semantic_detector import Detector


def evaluate(records, threshold):
    result = {}
    for category in ('buoy', 'bottle', 'pipe', 'box'):
        tp = fp = gt = negative_fp = distractor_fp = 0
        objects = {}
        for row in records:
            predictions = [p for p in row['predictions'] if p['score'] >= threshold]
            pairs = match(predictions, row['objects'])
            hits = sum(o['category'] == category for _, o in pairs)
            count = sum(o['category'] == category for o in row['objects'])
            tp += hits
            gt += count
            fp += sum(p['category'] == category for p in predictions)-hits
            if not row['buoys_present']:
                negative_fp += sum(p['category'] == category for p in predictions)
            distractor_fp += sum(p['category'] == category and any(
                o['category'] == 'distractor' and overlap(p['bbox'], o['bbox']) >= .5
                for o in row['objects']) for p in predictions)
            for obj in row['objects']:
                if obj['category'] == category:
                    bucket = objects.setdefault(obj['id'], {'tp': 0, 'gt': 0})
                    bucket['gt'] += 1
                    bucket['tp'] += any(o is obj for _, o in pairs)
        precision = tp/(tp+fp) if tp+fp else 0.
        recall = tp/gt if gt else 0.
        result[category] = {
            'tp': tp, 'fp': fp, 'fn': gt-tp, 'ground_truth': gt,
            'precision': precision, 'recall': recall,
            'f1': 2*precision*recall/(precision+recall) if precision+recall else 0.,
            'negative_frame_predictions': negative_fp, 'distractor_overlap_predictions': distractor_fp,
            'per_object': objects,
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, required=True)
    parser.add_argument('--dataset', type=Path, required=True)
    parser.add_argument('--models', type=Path, required=True, help='JSON model configurations')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--split', choices=('val', 'test'), required=True)
    parser.add_argument('--thresholds', type=Path, help='Validation-selected thresholds for test')
    args = parser.parse_args()
    if args.split == 'test' and args.thresholds is None:
        parser.error('--thresholds required for test, select on val first')
    args.output.mkdir(parents=True, exist_ok=False)
    import torch
    import ultralytics
    from ultralytics import YOLO, YOLOWorld
    torch.set_num_threads(2)
    cv2.setNumThreads(1)
    manifest = json.loads((args.dataset/'split_manifest.json').read_text())
    frames = [r for r in manifest['frames'] if r['split'] == args.split]
    configs = json.loads(args.models.read_text())
    selected = json.loads(args.thresholds.read_text()) if args.thresholds else {}
    metrics = []
    all_records = []
    for config in configs:
        if config['kind'] == 'onnx':
            model = Detector(config['weights'], confidence=.01)
        elif config['kind'] == 'world':
            model = YOLOWorld(config['weights'])
            model.set_classes(config['prompts'])
        else:
            model = YOLO(config['weights'])
        records = []
        for index, frame in enumerate(frames):
            path = Path(frame.get('image_path', args.capture/'underwater'/(frame['view']+'.png')))
            rgb = cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2RGB)

            def infer():
                if config['kind'] == 'onnx':
                    return [{'category': p['category'], 'score': p['detector_score'], 'bbox': p['bbox']}
                            for p in model.predict(rgb)]
                prediction = model.predict(source=rgb[:, :, ::-1].copy(), conf=.01,
                                           imgsz=640, rect=False, iou=.45,
                                           device='cpu', verbose=False)[0]
                return [{'category': prediction.names[int(cls)], 'score': score, 'bbox': box}
                        for box, cls, score in zip(prediction.boxes.xyxy.tolist(),
                                                  prediction.boxes.cls.tolist(),
                                                  prediction.boxes.conf.tolist())]

            if index == 0:
                infer()
            begin = time.perf_counter()
            predictions = infer()
            elapsed = (time.perf_counter()-begin)*1000
            records.append({**frame, 'model': config['name'], 'path': str(path),
                            'predictions': predictions, 'inference_cpu_ms': elapsed})
        if args.split == 'val':
            candidates = [(threshold, evaluate(records, threshold)['buoy'])
                          for threshold in (.05, .1, .15, .2, .25, .35, .45, .6)]
            # Same deterministic criterion for every model. Ties prefer the higher threshold.
            threshold, _ = max(candidates, key=lambda pair: (pair[1]['f1'], pair[0]))
            selected[config['name']] = threshold
        else:
            threshold = selected[config['name']]
        scores = evaluate(records, threshold)
        metrics.append({'model': config['name'], 'split': args.split, 'frames': len(frames),
                        'threshold': threshold, 'metrics': scores,
                        'fixed_025': evaluate(records, .25),
                        'per_capture': {name: evaluate([r for r in records if r.get('capture_id', 'capture') == name], threshold)
                                        for name in sorted({r.get('capture_id', 'capture') for r in records})},
                        'median_cpu_ms': float(np.median([r['inference_cpu_ms'] for r in records]))})
        all_records.extend(records)
        print(config['name'], args.split, threshold, scores['buoy'], flush=True)
    (args.output/'metrics.json').write_text(json.dumps(metrics, indent=2)+'\n')
    (args.output/'thresholds.json').write_text(json.dumps(selected, indent=2)+'\n')
    (args.output/'predictions.json').write_text(json.dumps(all_records, indent=2)+'\n')
    sources = [args.models, args.dataset/'split_manifest.json', Path(__file__),
               *[Path(c['weights']) for c in configs],
               *[Path(f.get('image_path', args.capture/'underwater'/(f['view']+'.png'))) for f in frames]]
    if args.thresholds:
        sources.append(args.thresholds)
    (args.output/'sources.json').write_text(json.dumps({
        'models': configs, 'split': args.split, 'selection': 'max buoy F1 on val; ties prefer higher threshold',
        'matching_iou': .5, 'inference_confidence': .01,
        'torch': torch.__version__, 'ultralytics': ultralytics.__version__,
        'sha256': {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
    }, indent=2)+'\n')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    positives = [f for f in frames if f['buoys_present']]
    negatives = [f for f in frames if not f['buoys_present']]
    chosen = [positives[0], positives[-1], negatives[-1]]
    fig, axes = plt.subplots(3, len(configs)+1, figsize=(4*(len(configs)+1), 8), squeeze=False)
    for row, frame in enumerate(chosen):
        path = Path(frame.get('image_path', args.capture/'underwater'/(frame['view']+'.png')))
        rgb = cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2RGB)
        axes[row, 0].imshow(annotate(rgb, frame['objects'], truth=True))
        axes[row, 0].set_title(frame['view']+' / GT', fontsize=8)
        for col, config in enumerate(configs, 1):
            record = next(r for r in all_records if r['model'] == config['name'] and r['view'] == frame['view'])
            predictions = [p for p in record['predictions'] if p['score'] >= selected[config['name']]]
            axes[row, col].imshow(annotate(rgb, predictions))
            axes[row, col].set_title(config['name']+f" / {selected[config['name']]:.2f}", fontsize=8)
    for ax in axes.flat:
        ax.axis('off')
    fig.tight_layout()
    fig.savefig(args.output/'comparison.png', dpi=140)
    plt.close(fig)


if __name__ == '__main__':
    main()
