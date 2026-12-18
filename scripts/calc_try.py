import re, subprocess, time, hashlib, os
os.makedirs("out", exist_ok=True)
log = open("out/calc-log.txt", "w")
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
        b = re.search(r'bounds="\[(\\d+),(\\d+)\\]\[(\\d+),(\\d+)\]"', tag)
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
def md5of(path):
    try:
        return hashlib.md5(open(path, "rb").read()).hexdigest()
    except Exception as e:
        return f"fail:{e}"

try:
    sh("adb shell am start -n dev.spyboy.iosruntime/.MainActivity")
    time.sleep(6)
    xml = dump("out/c-calc-home-ui.xml")
    say("calc home texts:", texts(xml)[:40])
    if tap_match(xml, ["Done"], "calc-done-home"):
        time.sleep(3); xml = dump("out/c-calc-home-ui.xml")
    if tap_match(xml, ["Got it"], "calc-got-it-home"):
        time.sleep(3); xml = dump("out/c-calc-home-ui.xml")
    for attempt in range(12):
        ts = texts(xml)
        if "Install" in ts:
            break
        say("calc home not settled attempt", attempt, ts[:20])
        # Pixel Launcher ANR blocks home: "Wait" never clears it (v165
        # runs); tap "Close app", HOME, relaunch, then keep polling.
        if any("isn't responding" in t for t in ts):
            say("calc ANR dialog attempt", attempt)
            if not tap_match(xml, ["Close app"], "calc-anr-close"):
                tap_match(xml, ["Wait"], "calc-anr-wait")
            time.sleep(3)
            sh("adb shell input keyevent 3"); time.sleep(3)
            sh("adb shell am start -n dev.spyboy.iosruntime/.MainActivity")
            time.sleep(4); xml = dump("out/c-calc-home-ui.xml")
            continue
        time.sleep(5); xml = dump("out/c-calc-home-ui.xml")
        if any("isn't responding" in t for t in texts(xml)):
            continue
        if tap_match(xml, ["Got it"], "calc-got-it-poll"):
            time.sleep(2); xml = dump("out/c-calc-home-ui.xml")
        if tap_match(xml, ["Done"], "calc-done-poll"):
            time.sleep(2); xml = dump("out/c-calc-home-ui.xml")
    say("calc home settled texts:", texts(xml)[:40])
    shot("out/c-calc-01-home.png")
    if not tap_match(xml, ["Install"], "calc-dock-install"):
        say("calc Install node missing, coord fallback tap 540 2221")
        tap_xy(540, 2221, "calc-dock-install-coord")
    for _try in range(8):
        time.sleep(4); xml = dump("out/c-calc-02-ui.xml")
        if texts(xml): break
        say("calc picker dump empty retry", _try)
    shot("out/c-calc-02-picker.png")
    say("calc picker texts:", texts(xml)[:40])
    if not tap_match(xml, ["sample-calculator-app"], "calc-fixture"):
        if tap_match(xml, ["Downloads", "Download"], "calc-downloads"):
            time.sleep(3); shot("out/c-calc-02b-downloads.png"); xml = dump("out/c-calc-02b-ui.xml")
            say("calc downloads texts:", texts(xml)[:40])
            if not tap_match(xml, ["sample-calculator-app"], "calc-fixture2"):
                tap_xy(430, 1210, "calc-fixture-coord")
        else:
            # Picker dump empty (v170 run): Recent rows are ui.xml,
            # guest-uikit-app.ipa, SwiftUIFixture.ipa, then
            # sample-calculator-app.ipa as the 4th row.
            tap_xy(430, 1210, "calc-fixture-coord")
    for _try in range(18):
        time.sleep(5); xml = dump("out/c-calc-03-ui.xml")
        if any("Calculator" in t for t in texts(xml)): break
        say("calc tile wait", _try, texts(xml)[:20])
    shot("out/c-calc-03-after-import.png")
    say("calc after-import texts:", texts(xml)[:60])
    if "IPA load failed" in texts(xml):
        say("calc IMPORT DIALOG:", texts(xml))
        tap_match(xml, ["OK"], "calc-dialog-ok", exact=True)
        time.sleep(2); xml = dump("out/c-calc-03b-ui.xml")
    if not tap_match(xml, ["CalculatorApp"], "calc-tile", exact=True):
        if not tap_match(xml, ["Calculator"], "calc-tile-loose"):
            if texts(xml):
                say("VERDICT calculator FAIL tile-not-found")
                raise SystemExit(0)
            # Dump empty: Settings, SwiftUIFixture, UIKit fixture,
            # then Calculator as the 4th tile in the top row.
            tap_xy(919, 321, "calc-tile-coord")
    time.sleep(10); shot("out/c-calc-04-launch.png"); xml = dump("out/c-calc-04-ui.xml")
    say("calc launch texts:", texts(xml)[:60])
    if tap_match(xml, ["Got it"], "calc-got-it-app"):
        time.sleep(3)
    time.sleep(3); xml = dump("out/c-calc-05-ui.xml")
    say("calc before-tap texts:", texts(xml)[:60])
    before = shot("out/c-calc-05-before-tap.png")
    for title, cx, cy in [("7", 166, 711), ("+", 955, 711), ("8", 429, 711), ("=", 955, 939)]:
        xml = dump(f"out/c-calc-tap-{title}-ui.xml")
        if not tap_match(xml, [title], f"calc-tap-{title}", exact=True):
            tap_xy(cx, cy, f"calc-tap-{title}-coord")
        time.sleep(3)
    xml = dump("out/c-calc-06-ui.xml")
    say("calc after-tap texts:", texts(xml)[:60])
    after = shot("out/c-calc-06-after-tap.png")
    say("calc md5 before", md5of(before), "after", md5of(after), "differ", md5of(before) != md5of(after))
    say("calc after-tap texts raw:", texts(xml))
    sh("adb shell input keyevent 4"); time.sleep(3)
    xml = dump("out/c-calc-08-home-ui.xml")
    say("calc back-home texts:", texts(xml)[:40])
    if tap_match(xml, ["Settings"], "calc-settings-status"):
        time.sleep(3); xml = dump("out/c-calc-08-settings-ui.xml")
        say("calc settings-status texts:", texts(xml)[:80])
        shot("out/c-calc-08-settings.png")
        tap_match(xml, ["Done"], "calc-settings-done")
        time.sleep(3)
    shot("out/c-calc-07-back.png")
except SystemExit:
    raise
except Exception as e:
    say("CALC TRY ERROR", repr(e))
log.close()
