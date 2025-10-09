import fitz
from io import BytesIO
import xml.etree.ElementTree as ET
from fontTools.ttLib import TTFont
from svgpathtools import parse_path
from fontTools.pens.basePen import BasePen
from fontTools.pens.transformPen import TransformPen
from typing import Union, List, Dict, Tuple, BinaryIO
from fontTools.ttLib.ttGlyphSet import _TTGlyphGlyf, _TTGlyphSetCFF, _TTGlyphSetGlyf
from pprint import pprint
from extractor.utils.logger import logger
import re
class SVGPen(BasePen):

    def __init__(self, glyphSet):
        BasePen.__init__(self, glyphSet)
        self.d = ""
        self._lastX = self._lastY = None

    def _moveTo(self, pt):
        ptx, pty = self._isInt(pt)
        self.d += "M{} {}".format(ptx, pty)
        self._lastX, self._lastY = pt

    def _lineTo(self, pt):
        ptx, pty = self._isInt(pt)
        if (ptx, pty) == (self._lastX, self._lastY):
            return
        elif ptx == self._lastX:
            self.d += "V{}".format(pty)
        elif pty == self._lastY:
            self.d += "H{}".format(ptx)
        else:
            self.d += "L{} {}".format(ptx, pty)
        self._lastX, self._lastY = pt

    def _curveToOne(self, pt1, pt2, pt3):
        pt1x, pt1y = self._isInt(pt1)
        pt2x, pt2y = self._isInt(pt2)
        pt3x, pt3y = self._isInt(pt3)
        self.d += "C{} {} {} {} {} {}".format(pt1x, pt1y, pt2x, pt2y, pt3x, pt3y)
        self._lastX, self._lastY = pt3

    def _qCurveToOne(self, pt1, pt2):
        pt1x, pt1y = self._isInt(pt1)
        pt2x, pt2y = self._isInt(pt2)
        self.d += "Q{} {} {} {}".format(pt1x, pt1y, pt2x, pt2y)
        self._lastX, self._lastY = pt2

    def _closePath(self):
        self.d += "Z"
        self._lastX = self._lastY = None

    def _endPath(self):
        self._closePath()

    @staticmethod
    def _isInt(tup):
        return [int(flt) if (flt).is_integer() else flt for flt in tup]


def glyph_to_svg_code(
    glyph: _TTGlyphGlyf, glyph_set: Union[_TTGlyphSetCFF, _TTGlyphSetGlyf], viewbox: str
) -> Union[str, None]:

    svg_str = (
        """<svg xmlns="http://www.w3.org/2000/svg" """
        """viewBox="{}">\n""".format(viewbox)
    )

    pen = SVGPen(glyph_set)
    tpen = TransformPen(pen, (1.0, 0.0, 0.0, -1.0, 0.0, 0.0))
    glyph.draw(tpen)
    d = pen.d
    if not len(d):
        return None

    svg_str += '\t<path d="{}"/>\n'.format(d)
    svg_str += "</svg>"
    if len(svg_str) > 0:
        return svg_str
    else:
        return None


def viewbox_settings(font: TTFont, adjust_view_box_to_glyph: bool = True):
    try:
        head = font["head"]
        if adjust_view_box_to_glyph:
            # it looks like compared to viewbox in the head table
            # the yMin and yMax are inverted
            x = head.xMin
            y = -head.yMax
            width = head.xMax - head.xMin
            height = head.yMax - head.yMin
            return """{} {} {} {}""".format(x, y, width, height)
        else:
            # Gather the fonts' UPM. For simplicity,
            # it's assumed that all fonts have the same UPM value.
            # If fetching the UPM value fails, default to 1000.
            upm = head.unitsPerEm
            return """0 -{} {} {}""".format(upm, upm, upm)
    except KeyError:
        upm = 1000
        return """0 -{} {} {}""".format(upm, upm, upm)


def get_bounding_box(path_data):
    path = parse_path(path_data)
    xmin, xmax, ymin, ymax = path.bbox()
    return xmin, ymin, xmax, ymax


def crop_svg(svg_content):
    tree = ET.ElementTree(ET.fromstring(svg_content))
    root = tree.getroot()

    # Initialize bounding box variables
    min_x, min_y, max_x, max_y = (
        float("inf"),
        float("inf"),
        float("-inf"),
        float("-inf"),
    )

    # Iterate through all path elements in the SVG
    for path_elem in root.findall(".//{http://www.w3.org/2000/svg}path"):
        path_d = path_elem.get("d")
        if path_d:
            xmin, ymin, xmax, ymax = get_bounding_box(path_d)
            min_x = min(min_x, xmin)
            min_y = min(min_y, ymin)
            max_x = max(max_x, xmax)
            max_y = max(max_y, ymax)

    # Calculate new width and height
    new_width = max_x - min_x
    new_height = max_y - min_y

    # Update the viewBox attribute
    root.set("viewBox", f"{min_x} {min_y} {new_width} {new_height}")
    root.set("width", str(new_width))
    root.set("height", str(new_height))

    # Return the modified SVG as a string
    return ET.tostring(root, encoding="unicode")


def update_tounicode_mapping(
    document: fitz.Document, page_number: int, font_name: str, new_mappings: List
):
    for font_tuple in document.get_page_fonts(page_number):
        if font_tuple[3] == font_name:
            for line in document.xref_object(font_tuple[0]).splitlines():
                line = line.strip()
                if line.startswith("/ToUnicode"):
                    stream_id = int(line.split()[1])
                    stream_decoded = document.xref_stream(stream_id).decode()
                    num_of_iters = re.findall(r"beginbfchar",stream_decoded)
                    
                    for bfchar in range(len(num_of_iters)):
                        start_spans = re.finditer(r"\d beginbfchar",stream_decoded)
                        end_spans = re.finditer(r"endbfchar",stream_decoded)
                        begin_st,end_st = list(start_spans)[bfchar].span()
                        begin_en,end_en = list(end_spans)[bfchar].span()
                        print(f"section span #{begin_st} to #{end_en}")
                        stream_decoded = (
                            stream_decoded[:begin_st]
                            + f"\n{len(new_mappings)} beginbfchar\n"
                            + "\n".join(new_mappings)
                            + "\nendbfchar"
                            + stream_decoded[end_en:]
                        )
                    new_stream_encoded = stream_decoded.encode()
                    document.update_stream(stream_id,new_stream_encoded,new=0)
                    document.bake()
                    break
    return document

def old_update_tounicode_mapping(
    document: fitz.Document, page_number: int, font_name: str, new_mappings: List
):
    for font_tuple in document.get_page_fonts(page_number):
        if font_tuple[3] == font_name:
            for line in document.xref_object(font_tuple[0]).splitlines():
                line = line.strip()
                if line.startswith("/ToUnicode"):
                    stream_id = int(line.split()[1])
                    old_stream_decoded = document.xref_stream(stream_id).decode()
                    start = old_stream_decoded.find("beginbfchar")
                    end = (
                        old_stream_decoded.find("endbfchar", start)
                        if start >= 0
                        else -1
                    )
                    if 0 <= start < end:
                        section = new_mappings
                        new_stream_decoded = (
                            old_stream_decoded[:start]
                            + "\n".join(section)
                            + old_stream_decoded[end:]
                        )
                        new_stream_encoded = new_stream_decoded.encode()
                        document.update_stream(stream_id, new_stream_encoded)
                        break

    return document


def load_document_font(
    document: fitz.Document, font_obj_id: str, raw: bool = False
) -> Union[Tuple[TTFont, None], Tuple[BinaryIO, None]]:
    try:
        font_name, font_type, font_subtype, font_data = document.extract_font(
            font_obj_id
        )
        if raw:
            font_bytes_io = BytesIO(font_data)
            font_bytes_io.seek(0)
            return font_bytes_io
        else:
            doc_page_font_content = TTFont(BytesIO(font_data))
            return doc_page_font_content
    except Exception as e:
        logger.error(
            f"Font {font_name} contents could not be loaded successfully in TrueType format: {e}"
        )
        return None


def extract_font_glyph_details(font: TTFont, font_name: str) -> Union[Dict, None]:
    try:
        viewbox = viewbox_settings(font)
        glyph_set = font.getGlyphSet()
        cmap = {}
        try:
            for code, name in font.getBestCmap().items():
                cmap[hex(code)] = name
        except:
            logger.error(f"No cmap has been found for font {font_name}")
            return {},False
        try:
            reversed_cmap = {v: k for k, v in cmap.items()}
            reversed_glyph_order = {x: i for i, x in enumerate(font.getGlyphOrder())}
            cmap_unicde_mapping = {
                f"{reversed_glyph_order[glyph_name]:#06x}".replace("0x", ""): unicode
                for unicode, glyph_name in cmap.items()
            }
        except:
            logger.error(f"No glyph dataset accessible from font file {font_name}")
            return {},False
        unmapped_glyphs = list(
            filter(
                lambda glyph_name: (
                    False
                    if font["glyf"][glyph_name].numberOfContours == 0
                    or glyph_name == ".notdef"
                    else True
                ),
                list(set(reversed_glyph_order.keys()) - set(reversed_cmap.keys())),
            )
        )
        return {
            "viewbox": viewbox,
            "glyph_set": glyph_set,
            "cmap": cmap,
            "reversed_cmap": reversed_cmap,
            "reversed_glyph_order": reversed_glyph_order,
            "cmap_unicde_mapping": cmap_unicde_mapping,
            "unmapped_glyphs": unmapped_glyphs,
        },True
    except Exception as e:
        logger.error(f"Error extracting font {font_name} glyph details: {e}")
        return None
