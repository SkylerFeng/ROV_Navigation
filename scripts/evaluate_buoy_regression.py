"""Check legacy pipe/box retention of frozen buoy detector candidates."""
import argparse
import hashlib
import json
from pathlib import Path

import cv2

from evaluate_buoy_detection import match
from semantic_detector import Detector


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, required=True)
    parser.add_argument('--models', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--confidences', type=float, nargs='+', default=[.25, .6])
    args = parser.parse_args()
    if any(not 0 < c < 1 for c in args.confidences):
        parser.error('Confidences must be between zero and one')
    files = sorted((args.dataset/'images/test').glob('*.png'))
    if not files:
        raise ValueError('No legacy test images found')
    configs = json.loads(args.models.read_text())
    sources = [args.models, Path(__file__),
               Path(__file__).with_name('evaluate_buoy_detection.py'),
               Path(__file__).with_name('semantic_detector.py'),
               *[Path(c['weights']) for c in configs], *files,
               *[args.dataset/'labels/test'/(p.stem+'.txt') for p in files]]
    hashes = {str(p): digest(p) for p in sources}
    args.output.mkdir(parents=True, exist_ok=False)
    import torch
    import ultralytics
    from ultralytics import YOLO, YOLOWorld
    torch.set_num_threads(2)
    cv2.setNumThreads(1)
    records = []
    metrics = []
    for config in configs:
        if config['kind'] == 'onnx':
            model = Detector(config['weights'], confidence=min(args.confidences))
        else:
            model = YOLOWorld(config['weights']) if config['kind'] == 'world' else YOLO(config['weights'])
            if config['kind'] == 'world':
                model.set_classes(config['prompts'])
        rows = []
        for path in files:
            bgr = cv2.imread(str(path))
            if bgr is None:
                raise ValueError(f'Cannot read {path}')
            h, w = bgr.shape[:2]
            truth = []
            for line in (args.dataset/'labels/test'/(path.stem+'.txt')).read_text().splitlines():
                cls, x, y, bw, bh = map(float, line.split())
                if cls not in (0, 1):
                    raise ValueError(f'Unexpected legacy class {cls}')
                truth.append({'id': str(len(truth)), 'category': ['pipe', 'box'][int(cls)],
                              'bbox': [(x-bw/2)*w, (y-bh/2)*h, (x+bw/2)*w, (y+bh/2)*h]})
            if config['kind'] == 'onnx':
                pred = [{'category': p['category'], 'score': p['detector_score'], 'bbox': p['bbox']}
                        for p in model.predict(bgr[:, :, ::-1].copy())]
            else:
                result = model.predict(bgr, conf=min(args.confidences), imgsz=640, rect=False,
                                       iou=.45, device='cpu', verbose=False)[0]
                pred = [{'category': result.names[int(c)], 'score': s, 'bbox': b}
                        for b, c, s in zip(result.boxes.xyxy.tolist(), result.boxes.cls.tolist(),
                                           result.boxes.conf.tolist())]
            rows.append({'model': config['name'], 'path': str(path), 'objects': truth, 'predictions': pred})
        for confidence in args.confidences:
            tp = fp = gt = buoy_fp = 0
            categories = {c: {'tp': 0, 'fp': 0, 'fn': 0} for c in ('pipe', 'box', 'buoy', 'bottle')}
            for row in rows:
                predictions = [p for p in row['predictions'] if p['score'] >= confidence]
                pairs = match(predictions, row['objects'])
                tp += len(pairs)
                fp += len(predictions)-len(pairs)
                gt += len(row['objects'])
                buoy_fp += sum(p['category'] == 'buoy' for p in predictions)
                for category, count in categories.items():
                    hits = sum(o['category'] == category for _, o in pairs)
                    count['tp'] += hits
                    count['fp'] += sum(p['category'] == category for p in predictions)-hits
                    count['fn'] += sum(o['category'] == category for o in row['objects'])-hits
            summary = {'model': config['name'], 'images': len(rows), 'confidence': confidence,
                       'tp': tp, 'fp': fp, 'fn': gt-tp, 'ground_truth': gt,
                       'buoy_false_predictions': buoy_fp, 'per_class': categories}
            metrics.append(summary)
            print(summary, flush=True)
        records.extend(rows)
    for path, before in hashes.items():
        if digest(path) != before:
            raise RuntimeError(f'Source changed during evaluation: {path}')
    (args.output/'metrics.json').write_text(json.dumps(metrics, indent=2)+'\n')
    (args.output/'predictions.json').write_text(json.dumps(records, indent=2)+'\n')
    (args.output/'sources.json').write_text(json.dumps({
        'models': configs, 'sha256': hashes, 'matching_iou': .5,
        'confidences': args.confidences, 'torch': torch.__version__,
        'ultralytics': ultralytics.__version__,
        'scope': 'Historical diagnostic set; previously inspected to motivate replay, not an untouched test.',
    }, indent=2)+'\n')


if __name__ == '__main__':
    main()
