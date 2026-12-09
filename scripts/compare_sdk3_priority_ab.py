"""Verify and compare camera-only SDK3 terrain-priority receipts from Codex Cloud."""

import argparse
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from re import fullmatch

from scripts import panda_sdk3_runtime as runtime
from scripts import sdk3_draw_trace_native as native
from scripts.compare_native_mdv3_rgb_pixels import read_verified_pixels, summarize_pixel_difference
from scripts.run_sdk3_draw_trace import validate_candidate_receipt


ARMS = ('off-0', 'candidate-off-0', 'candidate-off-1', 'off-1')
CAMERAS = ('road', 'wide')
REFERENCE_SHA = '93fc180b15fafb4c8904fa902583935be96e0bc92cacb53d401106946b5d17af'
TARGET = (7, 'road', 596, 494)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_trial(folder, arm, reference):
    report = read_json(folder / 'report.json')
    child = read_json(folder / 'native-child.json')
    state = read_json(folder / 'docker-state.json')
    watchdog = read_json(folder / 'watchdog.json')
    container = (folder / 'container-id.txt').read_text().strip()
    nonce = (folder / 'nonce.txt').read_text().strip()
    mode = arm.rsplit('-', 1)[0]
    require(fullmatch('[0-9a-f]{64}', container) and fullmatch('[0-9a-f]{32}', nonce)
            and (folder / 'remove.log').read_text().strip() == container,
            f'{arm}: owned container removal')
    require(state['Running'] is False and state['Pid'] == state['ExitCode'] == 0
            and state['OOMKilled'] is False and (folder / 'launcher.exit').read_text().strip() == '0',
            f'{arm}: complete Docker exit')
    require(child['spawn_attempted'] is True and child['pid'] == report['pid'] == watchdog['pid']
            and type(report['pid']) is int and report['pid'] > 0
            and child['returncode'] == child['server_returncode'] == 0
            and watchdog['timed_out'] is False
            and report['child_finalized_before_server_stop'] is True
            and report['provider_closed'] is True,
            f'{arm}: owned native and Xvfb exit')
    require(report['status'] == 'DRAW_TRACE_REPLAY_RECORDED' and report['mode'] == mode
            and report['nonce'] == nonce and fullmatch('[0-9a-f]{32}', report['process_uuid'])
            and report['sdk_sha256'] == runtime.SDK_SHA and report['core_sha256'] == runtime.CORE_SHA
            and report['panda_version'] == '1.10.13'
            and report['base_camera_sha256'] == native.BASE_CAMERA_SHA
            and report['reference_sha256'] == REFERENCE_SHA
            and report['seed'] == reference['seed'] and report['scenario'] == reference['scenario']
            and report['driver']['renderer'].lower().startswith('llvmpipe'),
            f'{arm}: registered native input and runtime identity')
    zero_fields = ('official_model_processes', 'onnx_inferences', 'extra_render_tasks',
                   'extra_gpu_queries', 'terminal_sync_calls')
    require(all(type(report[key]) is int and report[key] == 0 for key in zero_fields)
            and report['ort_module_loaded'] is False and report['model_weights_used'] is False
            and report['observer_is_intervention'] is False and report['trace_library_sha256'] is None
            and report['intentional_target_depth_mutation'] is False
            and report['observers_restored'] is True
            and report['source_stats_before'] == report['source_stats_after'] == dict.fromkeys(runtime.STATS_FIELDS, 0)
            and report['task_frame_count_delta'] == 14 and report['tasks_before'] == report['tasks_after']
            and {'PSSM.update', 'update main chase camera'} <= set(report['tasks_before']),
            f'{arm}: original untraced capture path')
    require(report['renderer_policy_modified'] is (mode == 'candidate-off'), f'{arm}: renderer arm')
    if mode == 'candidate-off':
        validate_candidate_receipt(report['renderer_candidate'])

    captures = report['captures']
    require(len(captures) == 7 and [row['pose'] for row in captures[1:]] == reference['previous_states'],
            f'{arm}: seven prescribed poses')
    images = {}
    prefix_matches = []
    for step, row in enumerate(captures, 1):
        require(row['step'] == step and row['task_frame_count_delta'] == step * 2
                and [image['camera'] for image in row['images']] == list(CAMERAS),
                f'{arm}: frame order at step {step}')
        for image in row['images']:
            camera = image['camera']
            require(image['shape'] == [604, 964, 3] and image['file'] == f'step{step}-{camera}.rgb.zlib'
                    and image['sha256'] == row[f'{camera}_sha256'], f'{arm}: RAW image identity')
            path = folder / image['file']
            require(path.is_file() and not path.is_symlink(), f'{arm}: missing original image')
            images[step, camera] = read_verified_pixels(folder, image)
            if step < 7:
                prefix_matches.append(image['sha256'] == reference['prefix_sha256'][step - 1][camera])
    identity = {key: report[key] for key in ('pid', 'process_uuid', 'mode', 'driver')}
    identity.update(container=container, nonce=nonce, historical_prefix_hash_matches=sum(prefix_matches),
                    historical_prefix_images=len(prefix_matches))
    return identity, tuple(row['pose'] for row in captures), images


def compare_images(left, right):
    keys = {(step, camera) for step in range(1, 8) for camera in CAMERAS}
    require(left.keys() == right.keys() == keys, 'complete fourteen image comparisons required')
    rows = []
    for step, camera in sorted(keys):
        lhs, rhs = left[step, camera], right[step, camera]
        stats = summarize_pixel_difference(lhs, rhs)
        target = None
        if (step, camera) == TARGET[:2]:
            x, y = TARGET[2:]
            target = [lhs[y, x].tolist(), rhs[y, x].tolist()]
        samples = [dict(xy=[x, y], left=lhs[y, x].tolist(), right=rhs[y, x].tolist())
                   for x, y in stats['first_12_changed_xy']]
        rows.append(dict(step=step, camera=camera, target_rgb=target, changed_rgb_sample=samples,
                         changed_pixels_outside_target=stats['changed_pixel_count'] - int(
                             target is not None and target[0] != target[1]), **stats))
    return dict(images=rows, exact_images=sum(row['bit_exact'] for row in rows),
                changed_pixels_outside_target=sum(row['changed_pixels_outside_target'] for row in rows))


def reconstructed_inputs(trials, lens_receipt, comparisons):
    import cv2
    import numpy as np

    from bigbench.image_adapter import camera_pair_to_model
    from bigbench.optical_calibration import PinholeIntrinsics, PinholeRectifier

    probe = read_json(lens_receipt)
    libraries = dict(numpy=np.__version__, opencv=cv2.__version__)
    require(probe['seed'] == 20261110 and probe['scenario'] == 's_curve_left_right'
            and probe['driver']['renderer'] == trials[ARMS[0]][0]['driver']['renderer']
            and probe['official_model_processes'] == probe['onnx_inferences'] == 0
            and libraries == probe['libraries'], 'matching measured lens receipt and image libraries')
    lens_rows = [{image['camera']: image['measured_intrinsics'] for image in row['images']}
                 for row in probe['captures']]
    require(len(lens_rows) == 2 and lens_rows[0] == lens_rows[1]
            and lens_rows[0].keys() == set(CAMERAS), 'consistent two-position lens measurement')
    intrinsics = {name: PinholeIntrinsics(**values) for name, values in lens_rows[0].items()}
    rectifier = PinholeRectifier(source_width=964, source_height=604)
    frames = {}
    for arm, (_, _, images) in trials.items():
        for step in range(1, 8):
            pair, _ = rectifier.rectify_pair(images[step, 'road'], images[step, 'wide'],
                                             road_intrinsics=intrinsics['road'],
                                             wide_intrinsics=intrinsics['wide'])
            tensor = camera_pair_to_model(pair.road, pair.wide)
            require(tensor.shape == (2, 6, 128, 256) and tensor.dtype == np.uint8, 'official image tensor shape')
            frames[arm, step] = pair, tensor
    rows = []
    for comparison in comparisons:
        left, right = comparison['left'], comparison['right']
        steps = []
        for step in range(1, 8):
            pair_left, tensor_left = frames[left, step]
            pair_right, tensor_right = frames[right, step]
            delta = np.abs(tensor_left.astype(np.int16) - tensor_right)
            steps.append(dict(step=step, canvas_exact={camera: getattr(pair_left, camera).sha256 ==
                                                        getattr(pair_right, camera).sha256 for camera in CAMERAS},
                              tensor_sha256=[sha256(tensor.tobytes()).hexdigest()
                                             for tensor in (tensor_left, tensor_right)],
                              changed_tensor_elements=int(np.count_nonzero(delta)),
                              changed_tensor_elements_by_camera={camera: int(np.count_nonzero(delta[index]))
                                                                 for index, camera in enumerate(CAMERAS)},
                              peak_tensor_element_delta=int(delta.max())))
        rows.append(dict(left=left, right=right, steps=steps))
    return dict(scope='offline_conversion_with_retained_probe_intrinsics', actual_onnx_feed_observed=False,
                libraries=libraries, lens_receipt_sha256=sha256(lens_receipt.read_bytes()).hexdigest(),
                comparisons=rows)


def analyze(root, lens_receipt=None):
    reference_path = root / 'reference.json'
    require(sha256(reference_path.read_bytes()).hexdigest() == REFERENCE_SHA, 'frozen pose reference hash')
    reference = read_json(reference_path)
    require((root / 'manager.exit').read_text().strip() == '0', 'incomplete campaign')
    trials = {name: verify_trial(root / name, name, reference) for name in ARMS}
    identities = {name: trial[0] for name, trial in trials.items()}
    require(all(len({identity[key] for identity in identities.values()}) == 4
                for key in ('container', 'process_uuid', 'nonce')), 'four distinct process identities')
    base = trials[ARMS[0]]
    require(all(trial[1] == base[1] and trial[0]['driver'] == base[0]['driver']
                for trial in trials.values()), 'arm poses and renderer must match exactly')
    comparisons = []
    for left, right in combinations(ARMS, 2):
        within = identities[left]['mode'] == identities[right]['mode']
        comparisons.append(dict(left=left, right=right, within_arm=within,
                                **compare_images(trials[left][2], trials[right][2])))
    result = dict(scope='prescribed_pose_camera_only_sdk3_llvmpipe', seed=reference['seed'],
                  scenario=reference['scenario'], reference_sha256=REFERENCE_SHA, poses=base[1],
                  native_processes=len(trials), verified_images=len(trials) * 14,
                  official_model_processes=0, onnx_inferences=0, identities=identities,
                  target=dict(step=TARGET[0], camera=TARGET[1], xy=TARGET[2:]), comparisons=comparisons)
    if lens_receipt is not None:
        result['reconstructed_inputs'] = reconstructed_inputs(trials, lens_receipt, comparisons)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--lens-receipt', type=Path, help='independent frozen SDK3 lens probe for offline I420')
    arguments = parser.parse_args()
    result = analyze(arguments.root, arguments.lens_receipt)
    with arguments.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write('\n')
