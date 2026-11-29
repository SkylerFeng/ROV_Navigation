"""Build a layout-disjoint dataset and adapt a detector for simulated buoys."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path


NAMES = ['pipe', 'box', 'buoy', 'bottle']


def prepare(captures, output):
    frames = []
    for capture in captures:
        metadata = json.loads((capture/'annotations.json').read_text())
        for frame in metadata['frames']:
            frames.append({**frame, 'capture_id': capture.name,
                           'image_path': str((capture/'underwater'/(frame['view']+'.png')).resolve()),
                           'original_view': frame['view'],
                           'view': capture.name+'_'+frame['view']})
    metadata = {'frames': frames}
    layouts = sorted({f['layout_id'] for f in metadata['frames']})
    if len(layouts) < 6:
        raise ValueError('At least six independent layouts required')
    train_end = int(len(layouts)*2/3)
    val_end = train_end + max(1, (len(layouts)-train_end)//2)
    groups = {layout: 'train' if i < train_end else 'val' if i < val_end else 'test'
              for i, layout in enumerate(layouts)}
    output.mkdir(parents=True, exist_ok=False)
    rows = []
    for split in ('train', 'val', 'test'):
        for kind in ('images', 'labels'):
            (output/kind/split).mkdir(parents=True)
    for frame in metadata['frames']:
        split = groups[frame['layout_id']]
        name = frame['view']
        source = Path(frame['image_path'])
        shutil.copy2(source, output/'images'/split/(name+'.png'))
        labels = []
        for obj in frame['objects']:
            if obj['category'] not in NAMES:
                continue
            x0, y0, x1, y1 = obj['bbox']
            labels.append(f"{NAMES.index(obj['category'])} {(x0+x1)/1280:.8f} "
                          f"{(y0+y1)/720:.8f} {(x1-x0)/640:.8f} {(y1-y0)/360:.8f}")
        (output/'labels'/split/(name+'.txt')).write_text('\n'.join(labels)+'\n')
        rows.append({**frame, 'split': split, 'sha256': hashlib.sha256(source.read_bytes()).hexdigest()})
    hashes = {split: {r['sha256'] for r in rows if r['split'] == split}
              for split in ('train', 'val', 'test')}
    for a, b in (('train', 'val'), ('train', 'test'), ('val', 'test')):
        if hashes[a] & hashes[b]:
            raise ValueError(f'Identical images in {a} and {b}')
    config = {'path': str(output.resolve()), 'train': 'images/train', 'val': 'images/val',
              'test': 'images/test', 'names': dict(enumerate(NAMES))}
    # JSON is valid YAML and preserves the exact configuration without extra dependency.
    (output/'dataset.yaml').write_text(json.dumps(config, indent=2)+'\n')
    (output/'split_manifest.json').write_text(json.dumps({
        'captures': [str(capture.resolve()) for capture in captures], 'layout_splits': groups, 'frames': rows,
        'training_input': 'raw underwater only', 'selection': 'validation only; test held out',
        'hard_negatives': 'red sphere without buoy stem, pipe, box, bottle, water reflections',
    }, indent=2)+'\n')
    return output/'dataset.yaml'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, nargs='+')
    parser.add_argument('--dataset', type=Path, required=True)
    parser.add_argument('--kind', choices=('prepare', 'yolo11', 'world'), required=True)
    parser.add_argument('--weights', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--epochs', type=int, default=20)
    parser.add_argument('--replay-dataset', type=Path, help='Legacy pipe/box dataset with independent train/val/test splits')
    args = parser.parse_args()
    if args.kind == 'prepare':
        if args.capture is None:
            parser.error('--capture is required for prepare')
        config = prepare(args.capture, args.dataset)
        if args.replay_dataset:
            manifest_path = args.dataset/'split_manifest.json'
            manifest = json.loads(manifest_path.read_text())
            replay_rows = []
            for split in ('train', 'val'):
                for source in sorted((args.replay_dataset/'images'/split).glob('*.png')):
                    name = 'legacy_'+source.stem
                    shutil.copy2(source, args.dataset/'images'/split/(name+'.png'))
                    labels = args.replay_dataset/'labels'/split/(source.stem+'.txt')
                    for line in labels.read_text().splitlines():
                        if int(line.split()[0]) not in (0, 1):
                            raise ValueError('Replay must use pipe=0 and box=1')
                    shutil.copy2(labels, args.dataset/'labels'/split/(name+'.txt'))
                    replay_rows.append({'source': str(source.resolve()), 'split': split,
                                        'sha256': hashlib.sha256(source.read_bytes()).hexdigest()})
            manifest['replay'] = replay_rows
            manifest['replay_policy'] = 'legacy train and val only; legacy test held out'
            manifest_path.write_text(json.dumps(manifest, indent=2)+'\n')
        print(config, flush=True)
        return
    if args.weights is None or args.output is None:
        parser.error('--weights and --output required for training')
    if args.output.exists():
        raise FileExistsError('Choose a fresh output')
    from ultralytics import YOLO, YOLOWorld
    model = YOLOWorld(str(args.weights)) if args.kind == 'world' else YOLO(str(args.weights))
    options = dict(data=str((args.dataset/'dataset.yaml').resolve()), epochs=args.epochs,
                   imgsz=640, batch=4, workers=0, device=0, seed=291129,
                   deterministic=True, project=str(args.output.parent.resolve()),
                   name=args.output.name, exist_ok=False, optimizer='AdamW',
                   lr0=.001, lrf=.1, patience=8, close_mosaic=5, amp=False,
                   plots=True, verbose=False, save=True, degrees=5., translate=.1,
                   scale=.25, fliplr=.5, flipud=0., mosaic=.5)
    if args.kind == 'world':
        from ultralytics.models.yolo.world import WorldTrainer
        model.train(trainer=WorldTrainer, **options)
    else:
        model.train(**options)
    best = Path(model.trainer.save_dir)/'weights/best.pt'
    (args.output/'adaptation.json').write_text(json.dumps({
        'kind': args.kind, 'initial_weights': str(args.weights.resolve()),
        'initial_sha256': hashlib.sha256(args.weights.read_bytes()).hexdigest(),
        'selected_weights': str(best), 'selected_sha256': hashlib.sha256(best.read_bytes()).hexdigest(),
        'training_options': options, 'selection': 'best validation fitness; no test selection',
    }, indent=2)+'\n')
    print('ADAPTATION_COMPLETE', best, flush=True)


if __name__ == '__main__':
    main()
