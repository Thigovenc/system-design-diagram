import json, asyncio, sys, os
from playwright.async_api import async_playwright
FPS = int(os.environ.get("FPS", 15))
LANG = os.environ.get("DEMO_LANG", "en")
SUFFIX = "" if LANG == "en" else f".{LANG}"
FRAMES = f"frames{SUFFIX}"
STILLS = [float(x) for x in sys.argv[1:]]  # if given, only capture these instants (seconds)
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width":1280,"height":720})
        await pg.goto("http://localhost:8765/demo.html")
        doc = json.load(open(f"arch{SUFFIX}.excalidraw")); plan = json.load(open(f"steps{SUFFIX}.json"))
        end = await pg.evaluate("async ([d,p,l]) => await window.init(d,p,l)", [doc, plan, LANG])
        await pg.evaluate("document.fonts.ready")
        os.makedirs(FRAMES, exist_ok=True)
        n = int(end * FPS)
        targets = set(int(s*FPS) for s in STILLS)
        for i in range(n + 1):
            await pg.evaluate(f"window.render({i/FPS})")
            if STILLS and i not in targets: continue
            path = f"{FRAMES}/f{i:04d}.jpg" if not STILLS else f"still{SUFFIX}_{i/FPS:.1f}.jpg"
            await pg.screenshot(path=path, type="jpeg", quality=92)
        print("end", end, "frames", n+1)
        await b.close()
asyncio.run(main())
