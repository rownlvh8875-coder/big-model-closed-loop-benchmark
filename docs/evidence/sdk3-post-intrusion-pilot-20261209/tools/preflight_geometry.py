"""Confirm the full native final ramp pair without importing or opening any ONNX."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import secrets
import sys

sys.path.insert(0, '/work/repo')
from bigbench.recorded_official_execution import clone
from scripts import panda_sdk3_diagnostic as owner
from scripts.sdk3_four_validation_native import bootstrap

def child(args):
    assert args.parent == os.getppid()
    assert Path('/tmp/.X11-unix/X99').is_socket()
    assert not Path('/model.onnx').exists() and not Path('/cd210').exists()
    receipt = dict(seed=args.seed, onnx_calls=0, model_processes=0)
    bootstrap(receipt)
    from bigbench.curved_lane_scenarios import SCENARIOS
    from bigbench.metadrive_camera import NativeMetaDriveProvider
    from bigbench.sdk3_native_ramp import describe, registered_lanes
    from scripts.sdk3_four_validation_trial import driver_info
    from pilot_audit import minimum_gate_length

    provider = NativeMetaDriveProvider(seed=args.seed, map_config=SCENARIOS['in_ramp'].map_config())
    try:
        lanes = registered_lanes(provider.env.current_map, 'in_ramp')
        a, b, index = lanes[-1].index
        adjacent = provider.env.current_map.road_network.graph[a][b][index - 1]
        assert 'BROKEN' in str(lanes[-1].line_types[0]) and 'BROKEN' in str(adjacent.line_types[1])
        length = minimum_gate_length(lanes[-1], adjacent)
        receipt.update(geometry=describe(lanes, 'in_ramp'), driver=driver_info(provider),
                       final_lane=list(lanes[-1].index), adjacent=list(adjacent.index),
                       final_gate_m=length, statuses=['SHARED_DASH', 'GATE_ALIGNED'],
                       onnxruntime_imported='onnxruntime' in sys.modules)
    finally:
        provider.close()
    receipt['provider_closed'] = True
    with Path('/out/geometry.json').open('x') as target:
        json.dump(receipt, target, indent=2, allow_nan=False)
        target.write('\n')
    return 0

if __name__ == '__main__':
    p = ArgumentParser()
    p.add_argument('seed', type=int)
    p.add_argument('--parent', type=int)
    args = p.parse_args()
    args.out = '/out'
    args.model_trial = False
    args.nonce = secrets.token_hex(16)
    if args.parent is not None:
        raise SystemExit(child(args))
    def command(values, parent):
        return [sys.executable, '-I','-S','-B',__file__,str(values.seed),'--parent',str(parent)]
    raise SystemExit(clone(owner.run_with_server,owned_child_command=command)(args))
