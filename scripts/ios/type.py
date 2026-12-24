"""Replaces the focused field's content on the iOS simulator. The text is
pasted (simulator pasteboard + Cmd+V), so accents and symbols survive and iOS
autocorrect cannot change it. Usage: python3 scripts/ios/type.py "text"
--keys: key by key like a person, nothing erased first (code and date boxes, where
backspace in an empty box jumps to the one before)."""
import os, subprocess, sys, unicodedata


def type_text(text, udid, run=subprocess.run):
    def axe(*a):
        return run(["axe", *a, "--udid", udid], capture_output=True, text=True)

    axe("key-combo", "--modifiers", "227", "--key", "4")   # Cmd+A
    axe("key", "42")                                        # delete
    axe("key-sequence", "--keycodes", ",".join(["42"] * 60), "--delay", "0.02")
    if text == "":
        print("typed: check it on the next screenshot")
        return 0
    paste = run(["xcrun", "simctl", "pbcopy", udid], input=text, text=True, capture_output=True)
    r = axe("key-combo", "--modifiers", "227", "--key", "25") if paste.returncode == 0 else paste  # Cmd+V
    if r.returncode:  # fallback: key by key, US layout, no accents
        ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
        r = run(["axe", "type", "--udid", udid, "--", ascii_text], capture_output=True, text=True)
    print("failed: " + (r.stderr or r.stdout or "")[-300:] if r.returncode else "typed: check it on the next screenshot")
    return r.returncode


def type_keys(text, udid, run=subprocess.run):
    for ch in text:
        r = run(["axe", "type", "--udid", udid, "--", ch], capture_output=True, text=True)
        if r.returncode:
            print("failed: " + (r.stderr or r.stdout or "")[-300:])
            return r.returncode
    print("typed: check it on the next screenshot")
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "--keys":
        sys.exit(type_keys(sys.argv[2], os.environ["UDID"]))
    type_text(sys.argv[1], os.environ["UDID"])
