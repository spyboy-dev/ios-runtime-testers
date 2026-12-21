import re, subprocess, time, hashlib
def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)
def dump(name):
    sh("adb shell uiautomator dump /sdcard/ui.xml")
    x = sh("adb exec-out cat /sdcard/ui.xml").stdout
    open(name, "w").write(x)
    return x
def shot(name):
    data = subprocess.run("adb exec-out screencap -p", shell=True, capture_output=True).stdout
    open(name, "wb").write(data)
    print("shot", name, len(data), flush=True)
def nodes(xml):
    out = []
    for m in re.finditer(r'<node[^>]*>', xml):
        tag = m.group(0)
        def attr(k):
            mm = re.search(k + r'=\"([^\"]*)\"', tag)
            return mm.group(1) if mm else ""
        b = re.search(r'bounds=\"\[(\d+),(\d+)\]\[(\d+),(\d+)\]\"', tag)
        if b:
            out.append((attr("text"), attr("content-desc"), attr("resource-id"),
                        tuple(int(b.group(i)) for i in range(1, 5))))
    return out
def texts(xml):
    return sorted(set(t for t, d, r, b in nodes(xml) if t) |
                  set(d for t, d, r, b in nodes(xml) if d))
def tap_match(xml, words, label):
    ns = nodes(xml)
    ns.sort(key=lambda n: 0 if (n[0].lower() in [w.lower() for w in words]
                                or n[1].lower() in [w.lower() for w in words]) else 1)
    for text, desc, rid, (x1, y1, x2, y2) in ns:
        hay = (text + " " + desc).lower()
        if any(w.lower() == hay.strip() or w.lower() in hay for w in words):
            x, y = (x1 + x2) // 2, (y1 + y2) // 2
            print("tap", label, repr(text), repr(desc), x, y, flush=True)
            sh(f"adb shell input tap {x} {y}")
            return True
    print("no match", label, words, flush=True)
    return False

def foreground_lines():
    out = sh("adb shell dumpsys window windows").stdout
    return [l.strip() for l in out.splitlines()
            if "mCurrentFocus" in l or "mFocusedApp" in l]

def recover_anr(xml, name="out/12-swiftui-home-ui.xml"):
    # Pixel Launcher ANR: "Wait" never clears it (v165 runs blocked there);
    # tap "Close app", HOME, relaunch, poll until home settles.
    for i in range(3):
        if not any("isn't responding" in t for t in texts(xml)):
            return xml
        print("ANR dialog swiftui attempt", i, flush=True)
        if not tap_match(xml, ["Close app"], "swiftui-anr-close"):
            tap_match(xml, ["Wait"], "swiftui-anr-wait")
        time.sleep(3)
        sh("adb shell input keyevent 3"); time.sleep(3)
        sh("adb shell am start -n dev.spyboy.iosruntime/.MainActivity")
        for j in range(6):
            time.sleep(4); xml = dump(name)
            ts = texts(xml)
            print("swiftui settle", j, ts[:20], foreground_lines(), flush=True)
            if any("isn't responding" in t for t in ts):
                if not tap_match(xml, ["Close app"], "swiftui-anr-close-settle"):
                    tap_match(xml, ["Wait"], "swiftui-anr-wait-settle")
                time.sleep(3)
                sh("adb shell input keyevent 3"); time.sleep(2)
                sh("adb shell am start -n dev.spyboy.iosruntime/.MainActivity")
                continue
            if tap_match(xml, ["Got it"], "swiftui-got-it-settle"):
                time.sleep(2); xml = dump(name); ts = texts(xml)
            if "Install" in ts or "Settings" in ts or "Done" in ts:
                return xml
            if ts and any("dev.spyboy.iosruntime" in l for l in foreground_lines()):
                return xml
    return xml

try:
    sh("adb shell am start -n dev.spyboy.iosruntime/.MainActivity")
    time.sleep(6)
    xml = dump("out/12-swiftui-home-ui.xml")
    print("swiftui home texts:", texts(xml)[:40], flush=True)
    xml = recover_anr(xml)
    # tap_test ends with settings sheet open; close it or dock Install is covered
    if tap_match(xml, ["Done"], "swiftui-done"):
        time.sleep(3); xml = dump("out/12-swiftui-home-ui.xml")
        print("swiftui after-done texts:", texts(xml)[:40], flush=True)
    xml = recover_anr(xml)
    if tap_match(xml, ["Got it"], "swiftui-got-it"):
        time.sleep(3); xml = dump("out/12-swiftui-home-ui.xml")
    xml = recover_anr(xml)
    if not tap_match(xml, ["Install"], "swiftui-dock-install"):
        print("SWIFTUI IMPORT NOT STARTED: Install not found", flush=True)
        raise SystemExit(0)
    time.sleep(4); shot("out/12-swiftui-picker.png"); xml = dump("out/12-ui.xml")
    print("swiftui picker texts:", texts(xml)[:40], flush=True)
    if not tap_match(xml, ["SwiftUIFixture"], "swiftui-fixture"):
        if tap_match(xml, ["Downloads", "Download"], "swiftui-downloads"):
            time.sleep(3); shot("out/13-swiftui-downloads.png"); xml = dump("out/13-ui.xml")
            print("swiftui downloads texts:", texts(xml)[:40], flush=True)
            tap_match(xml, ["SwiftUIFixture"], "swiftui-fixture2")
        else:
            sh("adb shell input tap 60 140"); time.sleep(2)
            shot("out/13-swiftui-drawer.png"); xml = dump("out/13-ui.xml")
            if tap_match(xml, ["Downloads", "Download"], "swiftui-downloads2"):
                time.sleep(3); shot("out/14-swiftui-downloads.png"); xml = dump("out/14-ui.xml")
                tap_match(xml, ["SwiftUIFixture"], "swiftui-fixture3")
    for _try in range(18):
        time.sleep(5); xml = dump("out/15-ui.xml")
        if any("SwiftUIFixture" in t for t in texts(xml)): break
        print("swiftui tile wait", _try, texts(xml)[:20], flush=True)
    shot("out/15-swiftui-after-import.png")
    print("swiftui after-import texts:", texts(xml)[:60], flush=True)
    # tap SwiftUIFixture tile if present
    if tap_match(xml, ["SwiftUIFixture"], "swiftui-tile"):
        time.sleep(10); shot("out/16-swiftui-launch.png"); xml = dump("out/16-ui.xml")
        print("swiftui launch texts:", texts(xml)[:60], flush=True)
        tap_match(xml, ["Got it"], "swiftui-got-it-app")
        time.sleep(3); shot("out/16b-swiftui-before-tap.png")
        if tap_match(xml, ["Increment"], "swiftui-increment"):
            time.sleep(3)
        elif sh("adb shell pidof dev.spyboy.iosruntime").stdout.strip():
            print("swiftui increment centre tap 540 1296.923077 guest 195 457", flush=True)
            sh("adb shell input tap 540 1296.923077"); time.sleep(3)
        shot("out/17-swiftui-tap.png"); xml = dump("out/17-ui.xml")
        print("swiftui tap texts:", texts(xml)[:60], flush=True)
        for n in (2, 3):
            if not sh("adb shell pidof dev.spyboy.iosruntime").stdout.strip():
                print(f"swiftui tap{n} skipped: process dead", flush=True); break
            print(f"swiftui increment centre tap{n} 540 1296.923077 guest 195 457", flush=True)
            sh("adb shell input tap 540 1296.923077"); time.sleep(3)
            shot(f"out/17{chr(96+n)}-swiftui-tap{n}.png"); xml = dump(f"out/17{chr(96+n)}-ui.xml")
            print(f"swiftui tap{n} texts:", texts(xml)[:60], flush=True)
        for f in ["out/16b-swiftui-before-tap.png", "out/17-swiftui-tap.png", "out/17b-swiftui-tap2.png", "out/17c-swiftui-tap3.png"]:
            try: print("md5", f, hashlib.md5(open(f, "rb").read()).hexdigest(), flush=True)
            except Exception as e: print("md5 fail", f, e, flush=True)
        sh("adb shell input keyevent 4"); time.sleep(3)
        shot("out/18-swiftui-back.png")
    else:
        print("SWIFTUI TILE NOT FOUND", flush=True)
except SystemExit:
    raise
except Exception as e:
    print("SWIFTUI TRY ERROR", repr(e), flush=True)
