"""Run frozen detectors on unlabelled photos without inventing detection metrics."""
import argparse
import hashlib
import json
from pathlib import Path

import cv2

from semantic_detector import Detector


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--photos', type=Path, required=True)
    parser.add_argument('--ids', nargs='+', required=True)
    parser.add_argument('--models', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    import torch
    from ultralytics import YOLO, YOLOWorld
    torch.set_num_threads(2)
    cv2.setNumThreads(1)
    configs = json.loads(args.models.read_text())
    files = [args.photos/(name+'.jpg') for name in args.ids]
    sources = [args.models, Path(__file__), *files, *[Path(c['weights']) for c in configs]]
    hashes = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    args.output.mkdir(parents=True, exist_ok=False)
    rows = []
    for config in configs:
        if config['kind'] == 'onnx':
            model = Detector(config['weights'], confidence=.01)
        else:
            model = YOLOWorld(config['weights']) if config['kind'] == 'world' else YOLO(config['weights'])
            if config['kind'] == 'world':
                model.set_classes(config['prompts'])
        for path in files:
            bgr = cv2.imread(str(path))
            if bgr is None:
                raise ValueError(f'Cannot read {path}')
            if config['kind'] == 'onnx':
                predictions = [{'category': p['category'], 'score': p['detector_score'], 'bbox': p['bbox']}
                               for p in model.predict(bgr[:, :, ::-1].copy())]
            else:
                result = model.predict(bgr, conf=.01, imgsz=640, rect=False, iou=.45,
                                       device='cpu', verbose=False)[0]
                predictions = [{'category': result.names[int(c)], 'score': s, 'bbox': box}
                               for box, c, s in zip(result.boxes.xyxy.tolist(), result.boxes.cls.tolist(),
                                                    result.boxes.conf.tolist())]
            rows.append({'model': config['name'], 'view': path.stem, 'path': str(path),
                         'predictions': predictions, 'scope': 'Unlabelled qualitative probe; no TP/FP/recall.'})
        print('PHOTO_PROBE_COMPLETE', config['name'], len(files), flush=True)
    for path, expected in hashes.items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != expected:
            raise RuntimeError(f'Source changed: {path}')
    (args.output/'predictions.json').write_text(json.dumps(rows, indent=2)+'\n')
    (args.output/'sources.json').write_text(json.dumps({'models': configs, 'sha256': hashes,
        'inference_confidence': .01, 'nms_iou': .45, 'input_size': 640,
        'scope': 'Unlabelled qualitative probe only'}, indent=2)+'\n')


if __name__ == '__main__':
    main()
