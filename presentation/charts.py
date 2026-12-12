"""Charts for the poster, from the lab's external-test results (assets/external_runs.json, read from the running app)."""
import json, pathlib
here = pathlib.Path(__file__).parent
runs = json.load(open(here / "assets/external_runs.json"))
FONT = 'font-family="Vazirmatn" font-size="13" fill="#342f41"'

def inside_bars(H=140):
    # share of unseen runs inside the predicted range (same numbers as the lab's test tab)
    gases = [("H₂", 83), ("CO", 89), ("CO₂", 86), ("CH₄", 77), ("Gas yield*", 0)]
    W, L, B, T = 700, 50, 32, 16; pw, ph = W - L - 10, H - B - T
    s = [f'<svg viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg" {FONT}>']
    for v in range(0, 101, 20):
        y = T + ph * (1 - v / 100)
        s.append(f'<line x1="{L}" x2="{W-10}" y1="{y:.1f}" y2="{y:.1f}" stroke="#ececf3"/><text x="{L-8}" y="{y+4:.1f}" text-anchor="end">{v}%</text>')
    bw = pw / len(gases)
    for i, (g, v) in enumerate(gases):
        x, w = L + i * bw + bw * 0.25, bw * 0.5; y = T + ph * (1 - v / 100)
        s.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{T+ph-y:.1f}" rx="4" fill="{"#08a866" if v >= 75 else "#c0392b"}"/>')
        s.append(f'<text x="{x+w/2:.1f}" y="{y-5:.1f}" text-anchor="middle" font-weight="700" fill="#211b3e" stroke="#fdfdff" stroke-width="4" paint-order="stroke">{v}%</text>')
        s.append(f'<text x="{x+w/2:.1f}" y="{H-10}" text-anchor="middle">{g}</text>')
    y80 = T + ph * 0.2
    s.append(f'<line x1="{L}" x2="{W-10}" y1="{y80}" y2="{y80}" stroke="#5b3fd6" stroke-width="2" stroke-dasharray="6 5"/>'
             f'<text x="{W-12}" y="{y80-6}" text-anchor="end" fill="#5b3fd6" font-weight="700">target ~80%</text>')
    return "".join(s) + "</svg>"

def co_ranges(H=160):
    co = sorted((r["gases"]["أول أكسيد الكربون CO"] for r in runs), key=lambda g: g["m"])
    W, L, B, T = 700, 50, 30, 10; pw, ph = W - L - 10, H - B - T
    Y = lambda v: T + ph * (1 - v / 60)
    s = [f'<svg viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg" {FONT}>']
    for v in range(0, 61, 20):
        s.append(f'<line x1="{L}" x2="{W-10}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#ececf3"/><text x="{L-8}" y="{Y(v)+4:.1f}" text-anchor="end">{v}%</text>')
    step = pw / len(co)
    for i, g in enumerate(co):
        x = L + step * (i + .5)
        s.append(f'<rect x="{x-5:.1f}" y="{Y(g["hi"]):.1f}" width="10" height="{Y(g["lo"])-Y(g["hi"]):.1f}" rx="3" fill="#cdeedd"/>')
        s.append(f'<circle cx="{x:.1f}" cy="{Y(g["m"]):.1f}" r="4.5" fill="{"#08a866" if g["inside"] else "#c0392b"}" stroke="#fff" stroke-width="1.2"/>')
    s.append(f'<text x="{L+pw/2}" y="{H-8}" text-anchor="middle">35 unseen runs, sorted by measured CO (vol %, dry, N₂-free)</text>')
    return "".join(s) + "</svg>", sum(g["inside"] for g in co)

if __name__ == "__main__":
    b, n = co_ranges()
    json.dump({"A": inside_bars(), "B": b}, open(here / "assets/charts.json", "w"))
    print("CO inside:", n, "of", len(runs))
