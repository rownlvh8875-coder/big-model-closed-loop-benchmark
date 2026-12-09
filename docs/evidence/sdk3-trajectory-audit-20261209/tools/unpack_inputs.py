"""Extract the sealed public inputs and recover byte-exact camera RGB from PNG."""

from argparse import ArgumentParser
import re
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

RUN = re.compile(r'baseline/trajectories/cd210-official/\d{2}-[a-f0-9]{64}/run\.json')
CAPTURE = re.compile(r'ramp-(?:previous|extension)/202611(?:09|10)/(?:report\.json|docker-state\.json|launcher\.exit|last-lane-\d+(?:\.\d+)?m-raw\.png)')


def unpack(archive, output):
    with ZipFile(archive) as z:
        names = z.namelist()
        if len(names) != 63 or len(set(names)) != len(names):
            raise ValueError('Unexpected input member count')
        for name in names:
            if not (RUN.fullmatch(name) or CAPTURE.fullmatch(name)):
                raise ValueError(f'Unexpected input path: {name}')
            target = output / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as stream:
                stream.write(z.read(name))
            if target.suffix == '.png':
                with Image.open(target) as frame:
                    if frame.mode != 'RGB' or frame.size != (964, 604):
                        raise ValueError(f'Unexpected image format: {name}')
                    with target.with_suffix('.rgb').open('xb') as raw:
                        raw.write(frame.tobytes())


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    unpack(args.archive, args.output)
