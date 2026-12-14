"""zones.py -- the SAFE ZONES of a 9:16 video (1080 x 1920) on Instagram Reels and TikTok, for engine/qc/qc.py.

Where the numbers come from:
- The app UI boxes: I measured the opaque pixels of Remotion's two safe-zone overlay images
  (https://remotion.media/elements/social-safe-zones/instagram-reels-interface-v3.png and .../tiktok-interface.png;
  Remotion says it measured them "at 9:16 from representative iOS captures of full-green videos in TikTok and Instagram Reels").
  Each box below = the measured UI element + about 12 px. Only the numbers are used; the images are not copied into the engine.
- The side crop: on a tall phone (19.5:9) both apps fill the screen, so a 9:16 video loses about 97 px on each side
  (1179 x 2556 screen: 1920 -> 2556 is x1.33, the video is 1437 px wide, 129 phone px = 97 video px cut off each side).
  An older edge check that caught text cut off on Instagram used x 100-980; it is the same number.
- Third-party guides disagree (TikTok bottom 320-480 px, Instagram bottom 310-420 px). They reserve space for a long caption.
  The measured caption block starts at y ~1715; a 3-line caption grows up to y ~1640. That band is a WARN, not a FAIL.

Every box = (x0, y0, x1, y1, name) in 1080 x 1920 pixels. FAIL boxes = the app's UI covers the text there.
"""

EDGE_X = 100          # x < 100 or x > 980: cut off on a tall phone (both apps)
EDGE_Y = 8            # the true frame edge at the top and bottom

ZONES = {
    "instagram": {
        "fail": [
            (0, 0, 1080, 125, "Instagram status bar"),
            (90, 125, 200, 240, "Instagram back button"),
            (880, 125, 1010, 240, "Instagram search button"),
            (895, 1085, 1080, 1900, "Instagram like / comment / share column"),
            (60, 1700, 895, 1900, "Instagram name + caption block"),
        ],
        "warn": [
            (60, 1600, 895, 1700, "Instagram caption block when the caption is long"),
        ],
    },
    "tiktok": {
        "fail": [
            (0, 0, 1080, 155, "TikTok search bar"),
            (930, 775, 1080, 1920, "TikTok profile / like / comment / share column"),
            (0, 1715, 930, 1910, "TikTok name + caption block"),
        ],
        "warn": [
            (0, 1620, 930, 1715, "TikTok caption block when the caption is long"),
        ],
    },
}


def zones_for(platform, w, h):
    """The FAIL and WARN boxes for 'instagram', 'tiktok' or 'both', scaled to a w x h frame. None when the frame is not 9:16."""
    if abs(w / h - 9 / 16) > 0.02:
        return None
    sx, sy = w / 1080.0, h / 1920.0
    names = ["instagram", "tiktok"] if platform == "both" else [platform]
    out = {"fail": [], "warn": []}
    for p in names:
        for kind in ("fail", "warn"):
            for x0, y0, x1, y1, nm in ZONES[p][kind]:
                out[kind].append((x0 * sx, y0 * sy, x1 * sx, y1 * sy, nm))
    out["edge_x"] = EDGE_X * sx
    out["edge_y"] = EDGE_Y * sy
    return out
