"""Locate bright clusters in ramp RGB rows using asphalt outside the paint window."""

from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
import csv
from itertools import groupby
import json
from math import hypot, isclose
from pathlib import Path
from statistics import median

WIDTH, HEIGHT = 964, 604
OFFSETS = (-32, 0, 32)
ASPHALT_OUTER = 90
ASPHALT_INNER = 70
MIN_CONTRAST = 25
SEARCH = 48


def luma(pixel):
    r, g, b = pixel
    return .299 * r + .587 * g + .114 * b


def pixel(rgb, x, y):
    start = 3 * (WIDTH * y + x)
    return rgb[start:start + 3]


def white(pixel_rgb):
    return min(pixel_rgb) >= 98 and max(pixel_rgb) - min(pixel_rgb) <= 48 and luma(pixel_rgb) >= 120


def legacy_match(rgb, x, y):
    """The archived colour mask finds the nearest light, low-saturation pixel."""
    cx, cy = round(x), round(y)
    if not 0 <= cx < WIDTH or not 2 <= cy < HEIGHT - 2:
        return None
    candidates = ((px, py) for py in range(cy - 2, cy + 3)
                  for px in range(max(0, cx - 16), min(WIDTH, cx + 17))
                  if white(pixel(rgb, px, py)))
    return min(candidates, key=lambda p: (p[0] - x) ** 2 + (p[1] - y) ** 2, default=None)


def bright_band(rgb, u, v):
    x, y = round(u), round(v)
    if not ASPHALT_OUTER <= x < WIDTH - ASPHALT_OUTER or not 0 <= y < HEIGHT:
        return None
    row = [luma(pixel(rgb, px, y)) for px in range(x - ASPHALT_OUTER, x + ASPHALT_OUTER + 1)]

    def sample(dx):
        return row[dx + ASPHALT_OUTER]

    left = median(sample(dx) for dx in range(-ASPHALT_OUTER, -ASPHALT_INNER + 1))
    right = median(sample(dx) for dx in range(ASPHALT_INNER, ASPHALT_OUTER + 1))
    asphalt = median(sample(dx) for dx in range(-ASPHALT_OUTER, ASPHALT_OUTER + 1)
                     if abs(dx) >= ASPHALT_INNER)
    threshold = asphalt + MIN_CONTRAST
    runs = []
    for bright, positions in groupby(range(-SEARCH, SEARCH + 1), key=lambda dx: sample(dx) >= threshold):
        if bright:
            columns = list(positions)
            if len(columns) >= 2 and columns[0] > -SEARCH and columns[-1] < SEARCH:
                runs.append((columns[0], columns[-1]))
    band = min(runs, key=lambda pair: abs(x + (pair[0] + pair[1]) / 2 - u), default=None)
    return {
        'center_luma': sample(0), 'negative_32_luma': sample(-32), 'positive_32_luma': sample(32),
        'asphalt_left_luma': left, 'asphalt_right_luma': right, 'asphalt_luma': asphalt,
        'center_minus_asphalt_luma': sample(0) - asphalt,
        'negative_32_minus_asphalt_luma': sample(-32) - asphalt,
        'positive_32_minus_asphalt_luma': sample(32) - asphalt,
        'band_width_px': band[1] - band[0] + 1 if band else None,
        'band_center_minus_projected_px': x + (band[0] + band[1]) / 2 - u if band else None,
        'projection_in_bright_band': bool(band and band[0] <= 0 <= band[1]),
    }


def read_reports(directory, scope):
    sites = []
    controls = []
    for seed in (20261109, 20261110):
        base = directory / str(seed)
        result = json.loads((base / 'report.json').read_text())
        state = json.loads((base / 'docker-state.json').read_text())
        assert result['seed'] == seed and result['status'] == 'CAPTURED' and result['provider_closed']
        assert result['model_processes'] == result['onnx_calls'] == 0 and not result['onnxruntime_imported']
        assert result['child_finalized_before_server_stop'] and state['ExitCode'] == 0 and not state['OOMKilled']
        assert int((base / 'launcher.exit').read_text()) == 0
        for pose in result['poses']:
            pose_station = pose['camera_last_lane_station_m']
            raw = (base / Path(pose['raw_png']).with_suffix('.rgb')).read_bytes()
            assert len(raw) == WIDTH * HEIGHT * 3 and sha256(raw).hexdigest() == pose['raw_sha256']
            targets = pose['left_edge']['points']
            terminal = pose.get('exact_terminal_projection', [])
            for role, marks in (('paint_sample', targets), ('historical_terminal', terminal)):
                for point in marks:
                    u, v = point['source_uv']
                    row = bright_band(raw, u, v)
                    sites.append(dict(scope=scope, seed=seed, camera_station_m=pose_station, role=role,
                                      target_station_m=point['longitudinal_m'], u_px=u, v_px=v,
                                      eligible=row is not None, **(row or {})))
            if 'exact_terminal_projection' in pose and not terminal:
                sites.append(dict(scope=scope, seed=seed, camera_station_m=pose_station, role='historical_terminal',
                                  target_station_m=9.686138650118949, u_px=None, v_px=None, eligible=False))
            recorded = {r['offset_x_px']: r for r in pose['negative_controls']}
            recorded[0] = pose['left_edge']
            for dx in OFFSETS:
                matched = []
                for point in targets:
                    u, v = point['source_uv']
                    target_x = u + dx
                    xy = legacy_match(raw, target_x, v)
                    residual = hypot(xy[0] - target_x, xy[1] - v) if xy else None
                    if scope == 'extension':
                        saved = next(p for p in recorded[dx]['points'] if p['longitudinal_m'] == point['longitudinal_m'])
                        assert saved['model_uv'] == [target_x, v]
                        assert saved['observed_uv'] == (list(xy) if xy else None)
                    matched.append(residual)
                    controls.append(dict(scope=scope, seed=seed, camera_station_m=pose_station,
                                         target_station_m=point['longitudinal_m'], offset_px=dx, shifted_u_px=target_x,
                                         chosen_u_px=xy[0] if xy else None, chosen_v_px=xy[1] if xy else None,
                                         residual_px=residual))
                non_null = [r for r in matched if r is not None]
                assert len(non_null) == recorded[dx]['matched_count']
                if non_null:
                    assert isclose(median(non_null), recorded[dx]['median_pixel_error_px'], abs_tol=1e-9)
    return sites, controls


def clean_summary(sites):
    groups = defaultdict(list)
    for site in sites:
        key = (site['scope'], site['role'], site['seed'], site['camera_station_m'])
        groups[key].append(site)
    summary = []
    for (scope, role, seed, camera_station), all_rows in sorted(groups.items()):
        rows = [r for r in all_rows if r['eligible']]
        in_band = [r for r in rows if r['projection_in_bright_band']]

        def med(key):
            return median(r[key] for r in rows) if rows else None

        summary.append(dict(scope=scope, role=role, seed=seed, camera_station_m=camera_station,
                            targets=len(all_rows), eligible=len(rows), center_in_band=len(in_band),
                            median_luma=med('center_luma'), median_left32_luma=med('negative_32_luma'),
                            median_right32_luma=med('positive_32_luma'), median_asphalt_luma=med('asphalt_luma'),
                            median_center_contrast=med('center_minus_asphalt_luma'),
                            band_width_range_px=[min(r['band_width_px'] for r in in_band),
                                                 max(r['band_width_px'] for r in in_band)] if in_band else None,
                            max_abs_band_center_error_px=max((abs(r['band_center_minus_projected_px'])
                                                             for r in in_band), default=None)))
    return summary


def write_csv(path, rows):
    fields = list(dict.fromkeys(key for r in rows for key in r))
    with path.open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fields)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument('previous', type=Path)
    parser.add_argument('extension', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    old, old_controls = read_reports(args.previous, 'previous')
    new, new_controls = read_reports(args.extension, 'extension')
    write_csv(args.output / 'ramp-photometry.csv', old + new)
    write_csv(args.output / 'ramp-legacy-controls.csv', old_controls + new_controls)
    with (args.output / 'ramp-photometry-summary.json').open('x') as stream:
        json.dump(clean_summary(old + new), stream, indent=2)
        stream.write('\n')
