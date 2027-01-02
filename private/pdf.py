"""The fonts and looks of the PDF report."""
import logging
import unicodedata
from pathlib import Path

from fpdf import FPDF

from . import files

logging.getLogger("fontTools").setLevel(logging.ERROR)
logging.getLogger("fpdf").setLevel(logging.ERROR)
# Carlito has the same shapes as Calibri. The rest are only for computers without it.
FONTS = [("/usr/share/fonts/truetype/crosextra/Carlito-Regular.ttf", "/usr/share/fonts/truetype/crosextra/Carlito-Bold.ttf"),
         ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
         ("C:/Windows/Fonts/calibri.ttf", "C:/Windows/Fonts/calibrib.ttf"),
         ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
         ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf")]
BLUE, GREY, LINE, INK = (207, 226, 243), (243, 243, 243), (183, 183, 183), (50, 50, 50)
LEFT, WIDTH, ROW = 20, 170, 6.6


def clean(t):
    return "".join(ch for ch in str(t) if unicodedata.category(ch) not in ("Cc", "Cf"))


def fonts(d):
    pair = next((f for f in FONTS if all(Path(x).is_file() for x in f)), None)
    if not pair:
        raise files.Bad("The font for PDFs is missing. Run the installer again.")
    d.add_font("main", "", pair[0])
    d.add_font("main", "B", pair[1])


class Doc(FPDF):
    words, number, draft = None, "", False

    def footer(self):
        if self.draft:  # drawn last, so nothing covers it
            self.set_font("main", "B", 34)
            self.set_text_color(200, 60, 60)
            with self.local_context(fill_opacity=0.3), self.rotation(40, 105, 170):
                self.text(105 - self.get_string_width(self.words["draft"]) / 2, 170, self.words["draft"])
        if self.pages_count > 1:
            self.set_xy(LEFT, -14)
            self.set_font("main", size=8)
            self.set_text_color(*INK)
            self.cell(WIDTH, 5, f"{self.number}   {self.words['page']} {self.page_no()} / {{nb}}", align="R")
