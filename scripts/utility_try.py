import re, subprocess, time, hashlib, os
os.makedirs("out", exist_ok=True)
log = open("out/utility-log.txt", "w")
def say(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True); log.write(s + "\n"); log.flush()
def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)
def dump(name):
    sh("adb shell uiautomator dump /sdcard/ui.xml")
    x = sh("adb exec-out cat /sdcard/ui.xml").stdout
    open(name, "w").write(x)
    return x
def shot(name):
    data = subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True).stdout
    open(name, "wb").write(data)
    say("shot", name, len(data))
    return name
def nodes(xml):
    out = []
    for m in re.finditer(r'<node[^>]*>', xml):
        tag = m.group(0)
        def attr(k):
            mm = re.search(k + r'="([^"]*)"', tag)
            return mm.group(1) if mm else ""
        b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tag)
        if b:
            out.append((attr("text"), attr("content-desc"), attr("resource-id"),
                        tuple(int(b.group(i)) for i in range(1, 5))))
    return out
def texts(xml):
    return sorted(set(t for t, d, r, b in nodes(xml) if t) |
                  set(d for t, d, r, b in nodes(xml) if d))
def tap_match(xml, words, label, exact=False):
    ns = nodes(xml)
    if exact:
        ns = [n for n in ns if n[0] in words or n[1] in words]
    else:
        ns.sort(key=lambda n: 0 if (n[0].lower() in [w.lower() for w in words]
                                    or n[1].lower() in [w.lower() for w in words]) else 1)
    for text, desc, rid, (x1, y1, x2, y2) in ns:
        hay = (text + " " + desc).lower()
        if any(w.lower() == hay.strip() or w.lower() in hay for w in words):
            x, y = (x1 + x2) // 2, (y1 + y2) // 2
            say("tap", label, repr(text), repr(desc), x, y)
            sh(f"adb shell input tap {x} {y}")
            return True
    say("no match", label, words)
    return False
def tap_xy(x, y, label):
    say("tap-coord", label, x, y)
    sh(f"adb shell input tap {x} {y}")
def tap_match_scrolled(xml, words, label, dump_name, exact=False, swipes=5):
    # Picker list and home grid grow past the fold as fixtures/apps
    # accumulate (v0.291: sample-stopwatch-app.ipa sat one row below
    # the picker fold, tile never imported). Scroll up and retry
    # instead of giving up on the first dump.
    if tap_match(xml, words, label, exact=exact):
        return True, xml
    for i in range(swipes):
        say("swipe-up", label, i)
        sh("adb shell input swipe 540 1800 540 700 400"); time.sleep(2)
        xml = dump(dump_name)
        say(label, "scroll", i, "texts:", texts(xml)[:40])
        if tap_match(xml, words, f"{label}-scroll{i}", exact=exact):
            return True, xml
    return False, xml
def md5of(path):
    try:
        return hashlib.md5(open(path, "rb").read()).hexdigest()
    except Exception as e:
        return f"fail:{e}"

# Guest canvas 390x844 logical points scaled to 1080x2400 screen.
# Button centers from fixture source frames (tools/guest-dylib/fixture-samples).
GUEST_TAPS = {
    "uikit": [("Increment", 540, 764)],
    "calculator": [("7", 166, 711), ("+", 955, 711), ("8", 429, 711), ("=", 955, 939)],
    "converter": [("Convert", 540, 754)],
    "todo": [("Add task", 540, 1664)],
    "counter": [("Add one", 540, 810), ("Add one", 540, 810)],
    "notes": [("Welcome", 540, 375), ("Save", 540, 1379)],
    "palette": [("R slider", 886, 910)],
    # First cell center on 1080x2400 (qemu frame bbox (20,402)-(239,621)
    # on 780x1688). Old (180,469) landed in the gap above the cell:
    # no didSelect, no detail push (v0.291 tester miss).
    "photogrid": [("Photo 0", 178, 738)],
    "stopwatch": [("Start", 249, 924), ("Stop", 540, 924)],
}
APPS = [
    ("calculator", "sample-calculator-app.ipa", "CalculatorApp",
     ["Calculator"], "15"),
    ("converter", "sample-converter-app.ipa", "ConverterApp",
     ["Converter", "10.0 km"], "6.2 mi"),
    ("todo", "sample-todo-app.ipa", "TodoApp",
     ["Todo", "Tasks: 2", "Wake up", "Ship it"], "Tasks: 3"),
    ("counter", "sample-counter-app.ipa", "CounterApp",
     ["Counter", "Count: 0"], "Count: 2"),
    ("notes", "sample-notes-app.ipa", "NotesApp",
     ["Notes", "Welcome"], "Saved:"),
    ("palette", "sample-palette-app.ipa", "PaletteApp",
     ["Palette", "R: 0"], "R:"),
    ("photogrid", "sample-photogrid-app.ipa", "PhotoGridApp",
     ["Photos"], "Photo 0"),
    ("stopwatch", "sample-stopwatch-app.ipa", "StopwatchApp",
     ["Stopwatch", "0.0"], "Frames:"),
]

def go_home(tag):
    sh("adb shell am start -n dev.spyboy.iosruntime/.MainActivity")
    time.sleep(6)
    xml = dump(f"out/u-{tag}-home-ui.xml")
    say(tag, "home texts:", texts(xml)[:40])
    if tap_match(xml, ["Got it"], f"{tag}-got-it-home"):
        time.sleep(3); xml = dump(f"out/u-{tag}-home-ui.xml")
    # Poll until the real home is up (dock Install + empty-state
    # or an installed tile): preparation may still be running
    # on a slow first launch.
    for attempt in range(18):
        ts = texts(xml)
        if "Install" in ts and ("No apps yet" in ts or any(
                t in ts for _, _, t, _, _ in APPS)):
            break
        say(tag, "home not settled attempt", attempt, ts[:20])
        if any("isn't responding" in t for t in ts):
            # Pixel Launcher ANR: "Wait" never clears it; close + relaunch.
            if not tap_match(xml, ["Close app"], f"{tag}-anr-close"):
                tap_match(xml, ["Wait"], f"{tag}-anr-wait")
            time.sleep(3)
            sh("adb shell input keyevent 3"); time.sleep(3)
            sh("adb shell am start -n dev.spyboy.iosruntime/.MainActivity")
            time.sleep(4); xml = dump(f"out/u-{tag}-home-ui.xml")
            if tap_match(xml, ["Got it"], f"{tag}-got-it-anr"):
                time.sleep(2); xml = dump(f"out/u-{tag}-home-ui.xml")
            continue
        time.sleep(5); xml = dump(f"out/u-{tag}-home-ui.xml")
        if tap_match(xml, ["Got it"], f"{tag}-got-it-poll"):
            time.sleep(2); xml = dump(f"out/u-{tag}-home-ui.xml")
    say(tag, "home settled texts:", texts(xml)[:40])
    if tap_match(xml, ["Done"], f"{tag}-done-home"):
        time.sleep(3); xml = dump(f"out/u-{tag}-home-ui.xml")
    return xml

for app, fname, tile, start_texts, expect in APPS:
    say("=== APP", app, fname, "tile", tile, "expect", expect, "===")
    xml = go_home(app)
    shot(f"out/u-{app}-01-home.png")
    if app == "uikit":
        # Capture runtime status line (init/proof outcome) once.
        if tap_match(xml, ["Settings"], "uikit-settings-open"):
            time.sleep(3); xml = dump("out/u-uikit-00-settings-ui.xml")
            say("settings texts:", texts(xml)[:80])
            shot("out/u-uikit-00-settings.png")
            tap_match(xml, ["Done"], "uikit-settings-done")
            time.sleep(3); xml = dump("out/u-uikit-00b-ui.xml")
            say("after-settings texts:", texts(xml)[:40])
    if not tap_match(xml, ["Install"], f"{app}-dock-install"):
        say("VERDICT", app, "FAIL install-button-not-found")
        continue
    time.sleep(4); shot(f"out/u-{app}-02-picker.png"); xml = dump(f"out/u-{app}-02-ui.xml")
    say(app, "picker texts:", texts(xml)[:40])
    base = fname[:-4]  # strip .ipa
    found, xml = tap_match_scrolled(xml, [base], f"{app}-fixture",
                                    f"out/u-{app}-02-scroll-ui.xml")
    if not found:
        if tap_match(xml, ["Downloads", "Download"], f"{app}-downloads"):
            time.sleep(3); shot(f"out/u-{app}-02b-downloads.png"); xml = dump(f"out/u-{app}-02b-ui.xml")
            say(app, "downloads texts:", texts(xml)[:40])
            tap_match_scrolled(xml, [base], f"{app}-fixture2",
                               f"out/u-{app}-02b-scroll-ui.xml")
    time.sleep(12); shot(f"out/u-{app}-03-after-import.png"); xml = dump(f"out/u-{app}-03-ui.xml")
    say(app, "after-import texts:", texts(xml)[:60])
    if "IPA load failed" in texts(xml):
        say(app, "IMPORT DIALOG:", texts(xml))
        tap_match(xml, ["OK"], f"{app}-dialog-ok", exact=True)
        time.sleep(2); xml = dump(f"out/u-{app}-03b-ui.xml")
        say(app, "after-dialog texts:", texts(xml)[:40])
    found, xml = tap_match_scrolled(xml, [tile], f"{app}-tile",
                                    f"out/u-{app}-03-scroll-ui.xml", exact=True)
    if not found:
        # tile label may be the display name without App suffix; retry loose
        found, xml = tap_match_scrolled(xml, [tile.replace("App", "")],
                                        f"{app}-tile-loose",
                                        f"out/u-{app}-03-scroll-ui.xml", swipes=2)
    if not found:
        say("VERDICT", app, "FAIL tile-not-found")
        sh("adb shell input keyevent 4"); time.sleep(3)
        continue
    time.sleep(10); shot(f"out/u-{app}-04-launch.png"); xml = dump(f"out/u-{app}-04-ui.xml")
    say(app, "launch texts:", texts(xml)[:60])
    if tap_match(xml, ["Got it"], f"{app}-got-it-app"):
        time.sleep(3)
    time.sleep(3); xml = dump(f"out/u-{app}-05-ui.xml")
    say(app, "before-tap texts:", texts(xml)[:60])
    before = shot(f"out/u-{app}-05-before-tap.png")
    start_seen = [t for t in start_texts if any(t in x for x in texts(xml))]
    say(app, "start texts seen:", start_seen)
    for title, cx, cy in GUEST_TAPS[app]:
        xml = dump(f"out/u-{app}-tap-{title}-ui.xml")
        hit = tap_match(xml, [title], f"{app}-tap-{title}", exact=True)
        if not hit:
            tap_xy(cx, cy, f"{app}-tap-{title}-coord")
        time.sleep(3)
    xml = dump(f"out/u-{app}-06-ui.xml")
    say(app, "after-tap texts:", texts(xml)[:60])
    after = shot(f"out/u-{app}-06-after-tap.png")
    got = [x for x in texts(xml) if expect in x]
    diff = md5of(before) != md5of(after)
    say(app, "md5 before", md5of(before), "after", md5of(after), "differ", diff)
    say(app, "expect seen:", got, "start seen:", start_seen)
    tap_pass = bool(got and diff)
    if tap_pass:
        say("VERDICT", app, "PASS expect=" + expect)
    else:
        say("VERDICT", app, f"FAIL expect-seen={got} shots-differ={diff}")
    if (not tap_pass) or app == "calculator":
        # Capture Settings status (Running vs Placeholder / load_failure).
        # Calculator gate requires Settings=Running even on tap PASS.
        sh("adb shell input keyevent 4"); time.sleep(3)
        xml = dump(f"out/u-{app}-08-home-ui.xml")
        if tap_match(xml, ["Settings"], f"{app}-settings-status"):
            time.sleep(3); xml = dump(f"out/u-{app}-08-settings-ui.xml")
            say(app, "settings-status texts:", texts(xml)[:80])
            shot(f"out/u-{app}-08-settings.png")
            tap_match(xml, ["Done"], f"{app}-settings-done")
            time.sleep(3)
    sh("adb shell input keyevent 4"); time.sleep(3)
    shot(f"out/u-{app}-07-back.png")

log.close()
