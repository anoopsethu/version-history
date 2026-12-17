"""The story cards of Version History.

Every inside card is the same four things, in the same place: one 3D sticker, one big number, one line
saying what it is, and one joke in a speech bubble. The cover, persona and summary have layouts of their own.

It is built from the deck (deck.build), which picks the cards, numbers and copy; this module shapes each
card for template/story.html. The 3D objects are Version History's own set, kept in template/illustrations.
"""
from __future__ import annotations

import os
import re

from deck import visible, n

FONT = "quicksand"        # rounded type: zenmaru | quicksand | dynapuff | comfortaa | sniglet | modak | fredoka | nunito | baloo | mplus
FONT_FAMILY = {"fredoka": "Fredoka", "nunito": "Nunito", "baloo": "Baloo 2", "mplus": "M PLUS Rounded 1c", "quicksand": "Quicksand",
               "comfortaa": "Comfortaa", "zenmaru": "Zen Maru Gothic", "dynapuff": "DynaPuff", "sniglet": "Sniglet", "modak": ["Modak", "Baloo 2"]}
PALETTE = os.environ.get("VH_PALETTE", "bold")   # pastel | bold (version 1's colours); VH_PALETTE previews the other
ALIGN = os.environ.get("VH_ALIGN", "center")   # inside cards: center | left
CARD_WIDTH = 960   # 960x1920 (1:2), a little narrower than Instagram's 9:16 (1080). Stills and video follow it.
SHOW_CREDIT = False   # the stickers are our own, so no credit line prints on the cover and summary
COVER_LAYOUT, PERSONA_LAYOUT, SUMMARY_LAYOUT = "title", "id", "board"   # options: title|brand|bleed · award|id|reveal · receipt|board|poster
BG_STYLE = "wall"          # background: wall | sun | block | shapes | plain (see BGFX in template/story.html)

# what each badge means, in a few words, for the persona ID card
# each badge shows as one short line on the persona card (the names in deck.py stay as they are for the design version)
BADGE_LABEL = {
    "Late-night shipper": "Night owl", "Spacing police": "Pixel police", "Patience of a saint": "Zen master",
    "Weekend warrior": "No weekends", "Streak keeper": "On a streak", "Talks to AI": "Talks, not types",
    "PR raiser": "Ships PRs",
}

# card → 3D object. Only objects in template/illustrations can be used; add a file there to use a new one.
ICON = {
    "glowup": "rocket", "hours": "chai", "lineup": "trophy", "manners": "praying-hands", "just": "chat-bubble",
    "screens": "polaroids", "spacing": "ruler", "night": "owl", "taste": "thumbs-down", "agree": "thumbs-up",
    "conductor": "robot", "toolmaker": "toolbox", "busiest": "desk-calendar", "stretch": "running-shoe", "streak": "flame",
    "words": "books", "figma": "pen-nib", "figmacomments": "comment-pin", "meetings": "alarm-clock",
    "tickets": "checkbox", "shipped": "parcel", "confessions": "floppy-disk", "color": "swatch-fan",
    "deletekey": "delete-key", "hoarder": "camera", "finals": "folder", "fonts": "type-block", "still": "bug",
    "bigone": "bullseye", "diff": "butterfly", "obsessions": "magnifying-glass", "motion": "spring", "font": "type-block",
    "found-emoji": "smiley", "found-reply": "chat-bubble", "found-exclaim": "megaphone", "found-caps": "megaphone",
    "found-questions": "question-mark", "found-love": "heart", "found-sorry": "adhesive-bandage", "found-praise": "trophy",
    "found-latest": "owl", "found-earliest": "alarm-clock", "found-weekend": "deck-chair", "found-quietday": "deck-chair",
    "found-quietmonth": "hourglass", "found-modelswitch": "robot", "found-models": "robot", "found-longchat": "chat-bubble",
    "found-concurrent": "robot", "found-latecommits": "owl", "found-commitday": "parcel", "found-filetype": "folder",
    "found-shotday": "camera", "found-imageday": "polaroids", "found-finaldepth": "folder",
    "found-pop": "party-popper", "found-lorem": "typewriter", "found-friday": "chai", "found-newyear": "party-popper",
    "changelog": "clipboard",
}
PERSONA_ICON = {"conductor": "robot", "prototyper": "light-bulb", "spacing": "ruler", "director": "clapperboard", "night": "owl",
                "screenshotter": "camera", "toolmaker": "toolbox", "explorer": "compass", "craftsperson": "artist-palette",
                "motion": "spring", "systems": "building-blocks",
                "maestro": "robot", "whisperer": "magnifying-glass", "undo": "eraser", "philosopher": "question-mark"}   # the secret ones
STAT_ICON = {"prompts": "keyboard", "hours": "hourglass", "commits": "parcel", "screenshots": "camera", "sub-agents": "robot", "agents": "robot",
             "words": "books", "streak": "flame", "growth": "rocket", "final": "folder", "fonts": "type-block", "days": "desk-calendar"}

# the card colour behind each object, picked so the object stands out from it (cream is the dark card in the bold palette)
BG = {
    "rocket": "sky", "chai": "mint", "trophy": "lilac", "praying-hands": "sky", "chat-bubble": "butter", "camera": "blush",
    "ruler": "lilac", "owl": "sky", "robot": "peach", "light-bulb": "lilac", "hourglass": "mint", "keyboard": "peach",
    "artist-palette": "cream", "parcel": "sky", "floppy-disk": "butter", "butterfly": "lilac", "adhesive-bandage": "blush",
    "spring": "cream", "flame": "sky", "delete-key": "sky", "swatch-fan": "lilac", "desk-calendar": "mint",
    "running-shoe": "sky", "bullseye": "mint", "magnifying-glass": "mint", "type-block": "lilac", "pen-nib": "butter",
    "comment-pin": "butter", "folder": "sky", "books": "cream", "polaroids": "blush", "eraser": "butter", "thumbs-up": "sky",
    "bug": "mint", "toolbox": "sky", "thumbs-down": "lilac", "alarm-clock": "blush", "checkbox": "lilac", "clipboard": "sky", "clapperboard": "peach",
    "compass": "lilac", "building-blocks": "mint", "smiley": "lilac", "megaphone": "butter", "question-mark": "butter",
    "heart": "sky", "party-popper": "lilac", "deck-chair": "sky", "typewriter": "blush",
}


def _cap(s: str) -> str:
    s = visible(s).strip()
    return s[:1].upper() + s[1:]


def _num(v, f="int"):
    if isinstance(v, (int, float)):
        return {"value": v, "f": f}
    return {"big": str(v)}


def card(c: dict, meta: dict):
    """One designed card → one simple card, or None to leave it out."""
    cid, lay = c["id"], c.get("layout")
    base = {"id": cid, "icon": ICON.get(cid, "light-bulb"), "quip": visible(c.get("quip", ""))}
    if c.get("source"):
        base["source"] = c["source"]          # a sourced comparison in the joke's place: the card names its source
    if c.get("page"):
        base["page"] = c["page"]              # the busiest day, printed on the desk calendar's page (template: datePages)
    if lay == "tease":
        return None
    if lay == "cover":
        # one centred description that also says what this is: "<name>’s year in design, told in N prompts."
        m = re.search(r"\*\*([\d,]+) (prompts|commits)\*\*", c["line"])
        who = meta.get("name") or "Your"
        line = (f"{who}’s year in design, told in **{m.group(1)} {m.group(2)}**." if m else f"{who}’s year in design.")
        # desktop puts the name in the title ("<name>’s Version History 2026"), so its line doesn't repeat it
        wide = (f"A year in design, told in **{m.group(1)} {m.group(2)}**." if m else "A year in design.") if meta.get("name") else line
        return {"id": "cover", "kind": "cover", "line": line, "line_wide": wide, "name": meta.get("name") or "", "year": meta.get("year")}
    if lay == "persona":
        return {"id": "persona", "kind": "persona", "icon": PERSONA_ICON.get(c.get("key") or meta.get("persona"), "light-bulb"),
                "word": c["word"], "line": c["line"], "secret": bool(c.get("secret") or meta.get("secret")),
                "badges": [{"name": b, "label": BADGE_LABEL.get(b, b)} for b in c.get("badges", [])[:3]]}
    if lay == "summary":
        return {"id": "summary", "kind": "summary"}
    if lay == "log":     # the changelog: a short list of release notes
        return {**base, "kind": "log", "caption": _cap(c["setup"]), "rows": c["log"]}
    if lay == "growth":
        a, b = c["pair"]
        return {**base, "kind": "stat", **_num(c["value"], "x"), "caption": _cap(c["setup"]),
                "sub": f"{n(a['v'])} prompts in {a['l']} → {n(b['v'])} in {b['l']}"}
    if lay == "compare":
        a, b = c["a"], c["b"]
        subs = {"manners": f"“Thank you”? Only {n(b['value'])} times.", "deletekey": f"and {n(b['value'])} you deleted"}
        caps = {"manners": "Times you said “please” to AI", "deletekey": "Lines of code you added"}
        out = {**base, "kind": "stat", **_num(a["value"]), "caption": caps.get(cid, _cap(a["label"])),
               "sub": subs.get(cid, f"vs {n(b['value'])} {b['label']}")}
        if cid == "manners":
            out["thanks"] = b["value"]          # the player's easter egg: type "thank you" and this goes up by one
        return out
    if lay == "word":
        word = c["word"] if c.get("glyph") else f"“{c['word']}”"
        return {**base, "kind": "word", "big": word, "glyph": bool(c.get("glyph")), "caption": _cap(c["setup"]),
                "sub": f"{n(c['count'])} {c['unit']}"}
    if lay == "ranking":
        top = c["rows"][0]
        kind = "model" if "model" in c.get("setup", "").lower() else "tool"
        return {**base, "kind": "word", "big": top["name"], "caption": f"Your top AI {kind} this year",
                "sub": f"{top['value']} of your {'sessions' if kind == 'model' else 'prompts'}"}
    if lay == "versions":
        rows = c.get("rows", [])
        x = next((r for r in rows if r.get("x")), None)
        main = next((r for r in rows if r["label"].lower().startswith("main")), None)
        then = (c.get("range") or {}).get("then", "the start")
        if x:
            return {**base, "kind": "stat", "big": x["x"], "caption": f"More prompts a month than in {then}",
                    "sub": f"and you moved from {main['then']} to {main['now']}" if main else f"{x['then']} → {x['now']} a month"}
        if main:
            return {**base, "kind": "word", "big": main["now"], "caption": "Your main AI tool now", "sub": f"it was {main['then']} in {then}"}
        return None
    if lay == "color":
        h = c["hex"].lstrip("#")
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
        light = 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.6
        return {**base, "kind": "swatch", "hex": c["hex"], "font": c.get("font"), "aaInk": "#161616" if light else "#ffffff",
                "caption": "Your colour & font of the year" if c.get("font") else "Your colour of the year", "sub": visible(c["line"])}
    if cid == "font":   # a font but no colour: the same card as colour & font, with only the type specimen
        return {**base, "kind": "swatch", "hex": None, "font": c["value"], "caption": "Your font of the year", "sub": c.get("unit", "")}
    if lay == "hours":
        return {**base, "kind": "word", "big": c["value"], "caption": _cap(c["setup"]), "sub": c.get("unit", "")}
    # hero
    sub = c.get("unit") or ""
    kind = "stat" if isinstance(c["value"], (int, float)) else "word"     # text values (a model, a time) use the word size
    return {**base, "kind": kind, **_num(c["value"], c.get("f", "int")), "caption": _cap(c["setup"]), "sub": sub}


def _stat_icon(label: str) -> str:
    low = label.lower()
    return next((icon for key, icon in STAT_ICON.items() if key in low), "light-bulb")


def build(deck: dict) -> dict:
    meta = deck["meta"]
    cards = [x for x in (card(c, meta) for c in deck["cards"]) if x]
    # the cover shows a pile of the person's own objects: a preview of their story
    pile = []
    for c in cards:
        if c.get("kind") in ("stat", "word") and c.get("icon") and c["icon"] not in pile:
            pile.append(c["icon"])
    for c in cards:
        if c.get("kind") == "cover":
            c["objects"] = pile[:6]
    s = deck["summary"]
    summary = {"name": s["name"], "window": s["window"], "persona": s["persona"],
               "persona_icon": PERSONA_ICON.get(meta.get("persona"), "light-bulb"),
               "stats": [dict(st, icon=_stat_icon(st["label"])) for st in (s.get("stats_more") or s["stats"])[:6]],
               "lists": [{"title": l["title"], "items": l["items"][:3]} for l in s.get("lists", [])],
               "badges": s.get("badges", [])[:3]}
    icons = sorted({c["icon"] for c in cards if c.get("icon")} | {summary["persona_icon"]} | {st["icon"] for st in summary["stats"]})
    return {"version": 1, "style": "simple", "font": FONT, "bgStyle": BG_STYLE, "palette": PALETTE, "align": ALIGN, "showCredit": SHOW_CREDIT, "width": CARD_WIDTH,
            "coverLayout": COVER_LAYOUT, "personaLayout": PERSONA_LAYOUT, "summaryLayout": SUMMARY_LAYOUT, "meta": meta, "cards": cards,
            "summary": summary, "icons": icons, "bg": BG, "credits": deck.get("credits")}
