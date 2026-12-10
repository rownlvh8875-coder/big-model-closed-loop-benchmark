"""Create auditable instrumentation overlays from the exact frozen Python sources."""
from pathlib import Path
import subprocess
import difflib

root = Path(__file__).resolve().parent
repo = root.parent / 'source-491a00d'
rev = '491a00ddf66f28ebc01cbfc6f8a625bf51465f4a'
overlay = root / 'code/overlay'

def record(path, changes):
    original = subprocess.check_output(['git', '-C', str(repo), 'show', f'{rev}:bigbench/{path}'], text=True)
    edited = original
    for match, replacement in changes:
        if edited.count(match) != 1:
            raise ValueError(f'Overlay match count changed: {path} {match!r}')
        edited = edited.replace(match, replacement)
    compile(edited, path, 'exec')
    (overlay / path).write_text(edited)
    return ''.join(difflib.unified_diff(original.splitlines(keepends=True), edited.splitlines(keepends=True),
                                       fromfile=f'a/bigbench/{path}', tofile=f'b/bigbench/{path}'))

audit_import = ("\n import sys\n sys.path.insert(0, '/pilot-code')\n"
                " from pilot_audit import PilotAudit, first_image_gate\n")
s_patch = record('full_s_validation.py', [
    (' speed_override = None if integrated else 8.\n', ' speed_override = None if integrated else 8.\n'
     + audit_import + " need(not integrated,'pilot requires registered fixed55')\n shadow=PilotAudit(lanes)\n"),
    ("pair=camera.capture(state);need(pair.road", "pair=camera.capture(state);\n   if step==1:first_image_gate(camera,pair)\n   need(pair.road"),
    ("rows.append(row);state=after;emit('STEP_COMMITTED')", "row['pilot']=shadow.observe(truth,after,step,'FULL_S_COMPLETED');rows.append(row);state=after;emit('STEP_COMMITTED')"),
    ("   if truth['intrusion_m']>0:outcome='LANE_INTRUSION';break\n   if truth['terminal_crossed']:outcome='FULL_S_COMPLETED';break",
     "   if shadow.status is not None:\n    outcome='FULL_S_COMPLETED' if shadow.status=='GATE_REACHED' else shadow.status\n    break"),
    (" emit('TRIAL_RECORDED');return report", " report['merge_pilot']=shadow.finish(rows,outcome,error,'FULL_S_COMPLETED')\n emit('TRIAL_RECORDED');return report"),
])
r_patch = record('sdk3_native_ramp.py', [
    ('    geometry = describe(lanes, scene)\n', '    geometry = describe(lanes, scene)\n'
     + ''.join('   '+line if line.strip() else line for line in audit_import.splitlines(keepends=True))
     + "    need(scene == 'in_ramp', 'pilot requires native entry ramp')\n"
       "    a, b, _ = lanes[-1].index\n"
       "    graph = camera.camera.provider.env.current_map.road_network.graph\n"
       "    shadow = PilotAudit(lanes, graph[a][b][1])\n"),
    ("            pair = camera.capture(state)\n", "            pair = camera.capture(state)\n"
       "            if step == 1:\n                first_image_gate(camera, pair)\n"),
    ("applied_world_action=bridge['applied_world_action'], route=truth,",
     "applied_world_action=bridge['applied_world_action'], route=truth,\n"
     "                               pilot=shadow.observe(truth, after, step, 'RAMP_COMPLETED'),"),
    ("            if truth['intrusion_m'] > 0:\n                outcome = 'LANE_INTRUSION'\n                break\n"
     "            if truth['terminal_crossed']:\n                outcome = 'RAMP_COMPLETED'\n                break",
     "            if shadow.status is not None:\n                outcome = shadow.status\n                break"),
    ("                extra_render_tasks=0)", "                extra_render_tasks=0,\n"
     "                merge_pilot=shadow.finish(frames, outcome, error, 'RAMP_COMPLETED'))"),
])
(root / 'code/runner-overlay.patch').write_text(s_patch + r_patch)
