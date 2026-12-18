"""PDF uchun shrift: o'zbekcha harflar (‘ ʻ) va kirill to'g'ri chiqishi uchun TTF."""
import os

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
_FONTS = None


def register_fonts():
    """Paketdagi DejaVu, bo'lmasa Windows Arial yoki tizimdagi DejaVu. -> (oddiy, qalin) shrift nomlari."""
    global _FONTS
    if _FONTS:
        return _FONTS
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    here = os.path.join(ASSETS, "fonts")
    windir = os.environ.get("WINDIR", r"C:\Windows")
    candidates = [
        (os.path.join(here, "DejaVuSans.ttf"), os.path.join(here, "DejaVuSans-Bold.ttf")),
        (os.path.join(windir, "Fonts", "arial.ttf"), os.path.join(windir, "Fonts", "arialbd.ttf")),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for reg, bold in candidates:
        if os.path.exists(reg) and os.path.exists(bold):
            pdfmetrics.registerFont(TTFont("KBFont", reg))
            pdfmetrics.registerFont(TTFont("KBFont-Bold", bold))
            _FONTS = ("KBFont", "KBFont-Bold")
            return _FONTS
    raise RuntimeError("PDF uchun shrift topilmadi (assets/fonts/DejaVuSans.ttf)")
