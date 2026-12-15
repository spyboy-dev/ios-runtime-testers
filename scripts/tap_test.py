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
    for text, desc, rid, (x1, y1, x2, y2) in nodes(xml):
        hay = (text + " " + desc).lower()
        if any(w.lower() == hay.strip() or w.lower() in hay for w in words):
            x, y = (x1 + x2) // 2, (y1 + y2) // 2
            say("tap", label, repr(text), repr(desc), x, y)
            sh(f"adb shell input tap {x} {y}")
            return True
    say("no match", label, words)
    return False
def texts(xml):
    return sorted(set(t for t, d, r, b in nodes(xml) if t) |
                  set(d for t, d, r, b in nodes(xml) if d))

# home already captured by workflow as 01/02; re-dump fresh
xml = dump("out/02-ui.xml")
say("home texts:", texts(xml))
shot("out/02-home.png")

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

# settings / about guest-ready check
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
