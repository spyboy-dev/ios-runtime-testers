import re, subprocess, time, os
os.makedirs("out", exist_ok=True)
log = open("out/tap-log.txt", "w")
def say(*a):
    s = " ".join(str(x) for x in a)
    print(s); log.write(s + "\n"); log.flush()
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
    say("shot", name, len(data))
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
def tap_match(xml, words, label):
    ns = nodes(xml)
    # exact text/desc match first (dock Install, not empty-state sentence)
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
def require_foreground(where):
    # Abort instead of tapping whatever replaced us (launcher,
    # crash dialog): focus must name our package. Empty focus dump
    # (seen v153 run1) relaunches once, then warns instead of aborting;
    # pid liveness is checked by the workflow.
    for attempt in range(3):
        out = sh("adb shell dumpsys window windows").stdout
        focus = [l.strip() for l in out.splitlines()
                 if "mCurrentFocus" in l or "mFocusedApp" in l]
        say("foreground at", where, attempt, focus)
        if any("dev.spyboy.iosruntime" in l for l in focus):
            return
        if focus:
            say("ABORT: package not foreground at", where)
            log.close()
            raise SystemExit(2)
        sh("adb shell am start -n dev.spyboy.iosruntime/.MainActivity")
        time.sleep(5)
    say("WARN: foreground empty after relaunch, continuing at", where)

def texts(xml):
    return sorted(set(t for t, d, r, b in nodes(xml) if t) |
                  set(d for t, d, r, b in nodes(xml) if d))

def foreground_lines():
    out = sh("adb shell dumpsys window windows").stdout
    return [l.strip() for l in out.splitlines()
            if "mCurrentFocus" in l or "mFocusedApp" in l]

def settle_home(where, tries=6):
    # After closing the ANR dialog the launcher restarts; HOME, relaunch
    # our app, then poll dumps until Install/Settings visible, our package
    # is foreground with stable texts, or tries run out. Re-closes any
    # ANR dialog that reappears during the poll.
    sh("adb shell input keyevent 3")
    time.sleep(3)
    sh("adb shell am start -n dev.spyboy.iosruntime/.MainActivity")
    xml = dump("out/02-ui.xml")
    for i in range(tries):
        time.sleep(4)
        xml = dump("out/02-ui.xml")
        ts = texts(xml)
        say("settle", where, i, "texts:", ts[:20], "focus:", foreground_lines())
        if any("isn't responding" in t for t in ts):
            say("ANR dialog during settle", where, i)
            if not tap_match(xml, ["Close app"], "anr-close-settle"):
                tap_match(xml, ["Wait"], "anr-wait-settle")
            time.sleep(3)
            sh("adb shell input keyevent 3"); time.sleep(2)
            sh("adb shell am start -n dev.spyboy.iosruntime/.MainActivity")
            continue
        if tap_match(xml, ["Got it"], "got-it-settle"):
            time.sleep(2); xml = dump("out/02-ui.xml"); ts = texts(xml)
        if "Install" in ts or "Settings" in ts:
            return xml
        if ts and any("dev.spyboy.iosruntime" in l for l in foreground_lines()):
            return xml
    return xml

def recover_anr(xml, where):
    # Pixel Launcher ANR dialog can sit over the app on emulator. "Wait"
    # never clears it (v165 runs 50089599066/50091358382 blocked there);
    # tap "Close app" so the launcher restarts, then settle home.
    for i in range(3):
        if not any("isn't responding" in t for t in texts(xml)):
            return xml
        say("ANR dialog at", where, "attempt", i)
        if not tap_match(xml, ["Close app"], "anr-close"):
            tap_match(xml, ["Wait"], "anr-wait")
        time.sleep(3)
        xml = settle_home(where)
        say("texts after ANR recovery:", texts(xml)[:40])
        if any("isn't responding" in t for t in texts(xml)):
            continue
        return xml
    return xml

# home already captured by workflow as 01/02; re-dump fresh
xml = dump("out/02-ui.xml")
say("home texts:", texts(xml))
xml = recover_anr(xml, "home")
# immersive overlay can cover home at launch; dismiss before anything
if tap_match(xml, ["Got it"], "got-it-home"):
    time.sleep(3); xml = dump("out/02-ui.xml")
    say("home texts after got-it:", texts(xml))
xml = recover_anr(xml, "after-got-it")
shot("out/02-home.png")
require_foreground("home")

# import flow: dock Install
if tap_match(xml, ["Install"], "dock-install"):
    time.sleep(4); shot("out/03-picker.png"); xml = dump("out/03-ui.xml")
    say("picker texts:", texts(xml)[:40])
    if not tap_match(xml, ["guest-uikit-app"], "fixture"):
        # navigate to Downloads
        if tap_match(xml, ["Downloads", "Download"], "downloads"):
            time.sleep(3); shot("out/04-downloads.png"); xml = dump("out/04-ui.xml")
            say("downloads texts:", texts(xml)[:40])
            tap_match(xml, ["guest-uikit-app"], "fixture2")
        else:
            # open drawer then Downloads
            sh("adb shell input tap 60 140"); time.sleep(2)
            shot("out/04-drawer.png"); xml = dump("out/04-ui.xml")
            say("drawer texts:", texts(xml)[:40])
            if tap_match(xml, ["Downloads", "Download"], "downloads2"):
                time.sleep(3); shot("out/05-downloads.png"); xml = dump("out/05-ui.xml")
                tap_match(xml, ["guest-uikit-app"], "fixture3")
    time.sleep(12); shot("out/06-after-import.png"); xml = dump("out/06-ui.xml")
    say("after-import texts:", texts(xml)[:60])
else:
    say("IMPORT NOT STARTED: Install not found")

# launch imported app: tap its tile (first unknown label above dock)
xml = dump("out/06-ui.xml")
known = {"install", "settings", "no apps yet", "home", "apps", "library",
         "close app", "wait"}
cands = [(t, d, b) for t, d, r, b in nodes(xml)
         if (t or d) and (t or d).lower() not in known
         and "tap install" not in (t or d).lower()
         and "gpu" not in (t or d).lower() and "responding" not in (t or d).lower()
         and b[3] < 1900 and b[1] > 300]
say("launch candidates:", cands[:10])
if cands:
    t, d, (x1, y1, x2, y2) = cands[0]
    say("tap app tile", repr(t), repr(d), (x1 + x2) // 2, (y1 + y2) // 2)
    sh(f"adb shell input tap {(x1+x2)//2} {(y1+y2)//2}")
    time.sleep(10); shot("out/09-app-launch.png"); xml = dump("out/09-ui.xml")
    say("app-launch texts:", texts(xml)[:60])
    # dismiss immersive "Got it" overlay (node match, else v149 coords)
    if not tap_match(xml, ["Got it"], "got-it"):
        say("no immersive overlay, skip fallback tap")
    time.sleep(3); shot("out/09b-before-tap.png"); xml = dump("out/09b-ui.xml")
    say("before-tap texts:", texts(xml)[:60])
    # tap Increment button bounds (node if exposed, else v149 bounds center)
    if not tap_match(xml, ["Increment"], "increment"):
        say("increment fallback tap 540 764"); sh("adb shell input tap 540 764")
    time.sleep(3)
    shot("out/10-app-tap.png"); xml = dump("out/10-ui.xml")
    say("app-tap texts:", texts(xml)[:60])
    import hashlib
    for f in ["out/09b-before-tap.png", "out/10-app-tap.png"]:
        try: say("md5", f, hashlib.md5(open(f, "rb").read()).hexdigest())
        except Exception as e: say("md5 fail", f, e)
    sh("adb shell input keyevent 4"); time.sleep(3)
    shot("out/11-back-home.png")
else:
    say("NO APP TILE TO LAUNCH")

# settings / about guest-ready check (relaunch if back exited)
sh("adb shell am start -n dev.spyboy.iosruntime/.MainActivity"); time.sleep(6)
xml = dump("out/07-ui.xml")
if tap_match(xml, ["Settings"], "settings"):
    time.sleep(3); shot("out/07-settings.png"); xml = dump("out/07-ui.xml")
    say("settings texts:", texts(xml)[:80])
    sh("adb shell input swipe 540 1800 540 700 400"); time.sleep(2)
    shot("out/08-settings-scroll.png"); xml = dump("out/08-ui.xml")
    say("settings-scroll texts:", texts(xml)[:80])
else:
    say("SETTINGS NOT FOUND")
log.close()
