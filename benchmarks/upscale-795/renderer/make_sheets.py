"""Regenerate every review sheet, and say which ones were stale.

The two sheets are built by separate scripts but read the SAME renderer modules, so any change to
`render_card`, `lines`, `layout_hint`, `holo_stamp`, `set_symbol`, `regions` or `diff_panel` invalidates both.
Running them by hand twice left `holdout-three-column.png` a stamp fix and a 2 px baseline fix behind the 30a
sheet, which is exactly the failure this removes.

    python make_sheets.py            # regenerate both
    python make_sheets.py --check    # report staleness, build nothing
"""
import os, sys, time, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
SHEETS = [("vis_compare_3col.py",  "a30-three-column.png",     "30a: input | ours | high-res elsewhere | ours-input"),
          ("vis_holdout_3col.py",  "holdout-three-column.png", "hold-out: input | ours | REAL reference | ours-reference")]
# Anything here changes what a sheet looks like. Kept explicit rather than globbed: a glob would drag in the
# eval and build scripts, which do not affect the rendered output.
DEPS = ["render_card.py", "lines.py", "layout_hint.py", "regions.py", "gradient_fill.py", "holo_stamp.py",
        "set_symbol.py", "bottom_lines.py", "watermark.py", "diff_panel.py", "rebuild_a30.py", "build_templates.py"]

def mtime(p):
    p = os.path.join(HERE, p)
    return os.path.getmtime(p) if os.path.exists(p) else 0.0

def stale():
    newest = max((mtime(d) for d in DEPS), default=0.0)
    which = max(DEPS, key=mtime) if DEPS else "?"
    return [(s, o, d, mtime(o) < newest) for s, o, d in SHEETS], newest, which

def main():
    rows, newest, which = stale()
    print(f"newest renderer module: {which} at {time.strftime('%H:%M:%S', time.localtime(newest))}")
    for _, out, desc, is_stale in rows:
        t = mtime(out)
        when = time.strftime('%H:%M:%S', time.localtime(t)) if t else "missing"
        print(f"  {'STALE  ' if is_stale else 'current'} {out:28s} {when}   {desc}")
    if "--check" in sys.argv:
        return 1 if any(r[3] for r in rows) else 0
    for script, out, _, _ in rows:
        print(f"\n--- {script} ---", flush=True)
        r = subprocess.run([sys.executable, script], cwd=HERE, capture_output=True, text=True)
        tail = [l for l in r.stdout.strip().splitlines() if l.strip()][-3:]
        print("\n".join(tail) or r.stderr.strip()[-500:])
        if r.returncode != 0:
            print(f"FAILED: {script} exited {r.returncode}"); return r.returncode
    print()
    for _, out, _ in SHEETS:
        print(f"  {out:28s} {time.strftime('%H:%M:%S', time.localtime(mtime(out)))}  "
              f"{os.path.getsize(os.path.join(HERE,out))//1024} KB")
    return 0

if __name__ == "__main__":
    sys.exit(main())
