"""Put the page together: page.html + train.mjs + the kernel. Run after `cargo build --release --lib --target
wasm32-unknown-unknown` in truck/.  python web/build.py KERNEL.wasm OUT_FOLDER"""
import base64
import pathlib
import sys

here = pathlib.Path(__file__).parent
out = pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
train = (here / "train.mjs").read_text().replace("export ", "")
page = (here / "page.html").read_text()
head = 'import { kernel, scene, refusal, ratio, ringTeeth, PARTS } from "./train.mjs";\n'
assert head in page                                  # one file, because a page opened from a folder may not import another
page = page.replace(head, train + "\n").replace("HOT\n", (here / "keep.html").read_text())
(out / "index.html").write_text(page)
(out / "kernel.js").write_text(f'const KERNEL = "{base64.b64encode(pathlib.Path(sys.argv[1]).read_bytes()).decode()}";\n')
print({p.name: p.stat().st_size for p in out.iterdir()})
