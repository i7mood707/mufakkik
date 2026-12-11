"""Make numbered contact sheets so a person can review collected photos quickly.

    python review_sheets.py data/piles/straw OUT_DIR       # writes OUT_DIR/straw_01.jpg, ...
    python review_sheets.py data/piles/straw --reject 3 17 40   # moves those photos to data/piles/_rejected/straw
Numbers are positions in the sorted file list, as printed on the sheets.
"""
import argparse
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

COLUMNS, ROWS, TILE = 8, 6, 150


def files(folder: Path) -> list[Path]:
    return sorted(p for p in folder.glob("*.jpg"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path, nargs="?")
    parser.add_argument("--reject", type=int, nargs="*")
    parser.add_argument("--keep", type=int, nargs="*", help="reject everything except these")
    args = parser.parse_args()
    paths = files(args.folder)
    if args.keep is not None:
        args.reject = [i for i in range(len(paths)) if i not in set(args.keep)]

    if args.reject is not None:
        target = args.folder.parent / "_rejected" / args.folder.name
        target.mkdir(parents=True, exist_ok=True)
        for number in args.reject:
            shutil.move(str(paths[number]), target / paths[number].name)
        print(f"moved {len(args.reject)} to {target}; {len(paths) - len(args.reject)} left")
        return

    args.out.mkdir(parents=True, exist_ok=True)
    font = ImageFont.load_default(size=22)
    per_sheet = COLUMNS * ROWS
    for sheet_number, start in enumerate(range(0, len(paths), per_sheet), 1):
        sheet = Image.new("RGB", (COLUMNS * TILE, ROWS * TILE), "white")
        draw = ImageDraw.Draw(sheet)
        for offset, path in enumerate(paths[start:start + per_sheet]):
            x, y = offset % COLUMNS * TILE, offset // COLUMNS * TILE
            with Image.open(path) as image:
                sheet.paste(ImageOps.fit(image.convert("RGB"), (TILE - 4, TILE - 4)), (x + 2, y + 2))
            label = str(start + offset)
            draw.rectangle((x + 2, y + 2, x + 12 + 13 * len(label), y + 28), fill="yellow")
            draw.text((x + 6, y + 3), label, fill="black", font=font)
        name = args.out / f"{args.folder.name}_{sheet_number:02d}.jpg"
        sheet.save(name, quality=80)
        print(name)


if __name__ == "__main__":
    main()
