"""Make the 9.686 m ramp alignment figure from the raw camera receipt."""
from argparse import ArgumentParser
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
from matplotlib import font_manager, pyplot as plt
from PIL import Image

from ramp_photometry import luma, pixel

parser = ArgumentParser()
parser.add_argument('capture', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--font', type=Path,
                    default=Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'))
args = parser.parse_args()
receipt = json.loads((args.capture / 'report.json').read_text())
pose = receipt['poses'][0]
assert receipt['seed'] == 20261110 and pose['camera_last_lane_station_m'] == 0
mark, = pose['exact_terminal_projection']
u, v = mark['source_uv']
x, y = round(u), round(v)
raw = (args.capture / Path(pose['raw_png']).with_suffix('.rgb')).read_bytes()
picture = Image.frombytes('RGB', (964, 604), raw)
font_manager.fontManager.addfont(args.font)
family = font_manager.FontProperties(fname=args.font).get_name()
plt.rcParams.update({'font.family': family, 'axes.unicode_minus': False})
fig, (image_axes, chart) = plt.subplots(1, 2, figsize=(12, 4.2), layout='constrained',
                                       gridspec_kw={'width_ratios': [1, 1.3]})
fig.suptitle('진입 램프 9.686 m 지점의 판정 경계와 점선', fontsize=17, fontweight='bold')
image_axes.imshow(picture, interpolation='none')
image_axes.set(xlim=(x - 102, x + 102), ylim=(y + 38, y - 38), title='시드 20261110 · 정지 카메라 0 m')
image_axes.axhline(y, color='white', alpha=.7, linestyle=':', linewidth=1)
colors = {0: '#10a5b3', -32: '#d56f07', 32: '#d56f07'}
for dx, color in colors.items():
    image_axes.plot(x + dx, y, 'o', markerfacecolor='none', markeredgecolor=color,
                   markeredgewidth=2, markersize=8)
image_axes.set_axis_off()
offsets = list(range(-90, 91))
values = [luma(pixel(raw, x + dx, y)) for dx in offsets]
chart.plot(offsets, values, color='#202e40', linewidth=1.45)
chart.axvspan(-90, -70, alpha=.14, color='#65758a', label='아스팔트 표본')
chart.axvspan(70, 90, alpha=.14, color='#65758a')
chart.scatter([0], [values[90]], color=colors[0], label='경계 투영점', zorder=4)
chart.scatter([-32, 32], [values[58], values[122]], color=colors[32], label='±32 px 대조점', zorder=4)
chart.set(xlim=(-90, 90), xlabel='투영점 기준 가로 위치 (px)', ylabel='밝기 (BT.601, 0~255)')
chart.legend(loc='upper left', frameon=False, fontsize=9, ncol=1)
chart.grid(axis='y', alpha=.2)
fig.savefig(args.output, dpi=150, facecolor='white')
