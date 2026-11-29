#!/usr/bin/env python3
"""Fail if the built site's fonts are broken.

Usage:  hugo --minify && python3 scripts/check-fonts.py public

Checks the generated site (standard library only) for the mistakes that have
actually happened or nearly happened here:

  1. a font-face points at a file that is not in the build, or is not a WOFF2;
  2. a font file has no GSUB table, which silently disables ligatures,
     small caps and old-style figures (the Google Fonts build of Libertinus,
     and upstream's own WOFF2/TTF files, are like this; only the OTF source
     has the features);
  3. the font stacks in custom.scss name no look-alike fonts, or a rule that
     starts with one of our fonts falls back to the browser default with no
     later rule replacing it (the theme itself writes `sans-serif`);
  4. a font family is used in a rule but never declared with @font-face;
  5. the pages ask Google Fonts for Libertinus, which has no GSUB.
"""
import glob, os, re, struct, sys

OURS = re.compile(r"^Libertinus", re.I)
GENERIC = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui",
           "ui-monospace", "ui-serif", "ui-sans-serif", "inherit", "initial", "unset"}

# Table tags WOFF2 abbreviates to an index (spec, section 5.1).
KNOWN = ["cmap","head","hhea","hmtx","maxp","name","OS/2","post","cvt ","fpgm","glyf",
         "loca","prep","CFF ","VORG","EBDT","EBLC","gasp","hdmx","kern","LTSH","PCLT",
         "VDMX","vhea","vmtx","BASE","GDEF","GPOS","GSUB","EBSC","JSTF","MATH","CBDT",
         "CBLC","COLR","CPAL","SVG ","sbix","acnt","avar","bdat","bloc","bsln","cvar",
         "fdsc","feat","fmtx","fvar","gvar","hsty","just","lcar","mort","morx","opbd",
         "prop","trak","Zapf","Silf","Glat","Gloc","Feat","Sill"]


def woff2_tables(data):
    """Return the set of table tags in a WOFF2 file, or None if it is not one."""
    if data[:4] != b"wOF2":
        return None
    n = struct.unpack(">H", data[12:14])[0]
    pos, tags = 48, set()

    def base128():
        nonlocal pos
        v = 0
        for _ in range(5):
            b = data[pos]; pos += 1
            v = (v << 7) | (b & 0x7F)
            if not b & 0x80:
                return v
        raise ValueError("bad UIntBase128")

    for _ in range(n):
        flags = data[pos]; pos += 1
        idx, ver = flags & 0x3F, flags >> 6
        if idx == 63:
            tag = data[pos:pos + 4].decode("latin-1"); pos += 4
        else:
            tag = KNOWN[idx]
        base128()                                    # origLength
        transformed = (ver != 3) if tag in ("glyf", "loca") else (ver != 0)
        if transformed:
            base128()                                # transformLength
        tags.add(tag)
    return tags


def split_family_list(value):
    items = [x.strip().strip("\"'") for x in re.split(r",(?![^()]*\))", value)]
    return [x for x in items if x]


def main(root):
    errors = []
    css_files = glob.glob(os.path.join(root, "css", "*.css"))
    if not css_files:
        sys.exit("check-fonts: no CSS found under %s/css (did you run hugo?)" % root)
    css = "\n".join(open(f, encoding="utf-8").read() for f in css_files)
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)

    # 1 + 2: every @font-face
    declared = set()
    for block in re.findall(r"@font-face\s*\{([^}]*)\}", css):
        fam = re.search(r"font-family:\s*([^;}]+)", block)
        if not fam:
            continue
        family = fam.group(1).strip().strip("\"'")
        if not OURS.match(family):
            continue
        declared.add(family.lower())
        for url in re.findall(r"url\(\s*[\"']?([^\"')]+)[\"']?\s*\)", block):
            path = os.path.join(root, url.split("?")[0].lstrip("/"))
            if not os.path.isfile(path):
                errors.append("%s: %s is declared but missing from the build" % (family, url))
                continue
            tags = woff2_tables(open(path, "rb").read())
            if tags is None:
                errors.append("%s: %s is not a WOFF2 file" % (family, url))
            elif "GSUB" not in tags:
                errors.append("%s: %s has no GSUB table, so ligatures, small caps and "
                              "old-style figures are silently off. Rebuild it from the "
                              "upstream OTF (see static/fonts/README.md)." % (family, url))
    for want in ("libertinus sans", "libertinus serif display", "libertinus mono"):
        if want not in declared:
            errors.append("no @font-face for %r" % want)

    # 3: the stacks in custom.scss must name real look-alikes, not just a
    #    generic keyword.
    stacks = dict(re.findall(r"(--font-[\w-]+):\s*([^;}]+)", css))
    overrides = {"libertinus sans": "var(--font-text)",
                 "libertinus serif display": "var(--font-head)",
                 "libertinus mono": "var(--font-mono)"}
    for name in sorted(set(("--font-text", "--font-head", "--font-mono")) | set(stacks)):
        if name not in stacks:
            errors.append("%s is not defined" % name)
            continue
        items = split_family_list(stacks[name])
        if not [i for i in items[1:] if i.lower() not in GENERIC]:
            errors.append("%s falls straight back to the browser default" % name)

    # 4: every other font-family rule that starts with one of our fonts. The
    #    theme writes `"Libertinus ...", sans-serif`; that is fine only if a
    #    later rule overrides it with our stack (same selector, later wins).
    body = re.sub(r"@font-face\s*\{[^}]*\}", "", css)
    last_override = {k: body.rfind(v) for k, v in overrides.items()}
    for m in re.finditer(r"(?<![\w-])font-family:\s*([^;}]+)", body):
        decl = m.group(1).replace("!important", "").strip()
        if "var(" in decl:
            continue
        items = split_family_list(decl)
        if not items or not OURS.match(items[0]):
            continue
        first = items[0].lower()
        if first not in declared:
            errors.append("font-family starts with %r, which has no @font-face" % items[0])
        if [i for i in items[1:] if i.lower() not in GENERIC]:
            continue
        if m.start() < last_override.get(first, -1):
            continue
        errors.append("font-family %r falls straight back to the browser default and "
                      "nothing later overrides it with the fallback stack" % decl)

    # 5: pages must not ask Google for Libertinus
    for page in glob.glob(os.path.join(root, "**", "*.html"), recursive=True):
        if re.search(r"fonts\.googleapis\.com[^\"']*Libertinus", open(page, encoding="utf-8", errors="ignore").read()):
            errors.append("%s loads Libertinus from Google Fonts (no GSUB there)" % os.path.relpath(page, root))
            break

    if errors:
        print("check-fonts: FAILED")
        for e in errors:
            print("  - " + e)
        sys.exit(1)
    print("check-fonts: ok (%d font families declared, all with GSUB and fallbacks)" % len(declared))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "public")
