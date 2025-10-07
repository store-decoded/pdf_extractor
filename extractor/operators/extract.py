from typing import (
    List,
    Dict,
    Optional,
    Sequence,
    cast,
    BinaryIO,
)
import re
import requests
from pdfminer.layout import LAParams
from pdfminer.pdfpage import PDFPage
from pdfminer.pdfdevice import PDFDevice
from pdfminer.pdfinterp import PDFResourceManager, PDFPageInterpreter
from pdfminer.pdfcolor import PDFColorSpace
from pdfminer.pdffont import PDFFont
from pdfminer.pdffont import PDFUnicodeNotDefined
from pdfminer.pdfpage import PDFPage
from pdfminer.pdftypes import PDFStream
from pdfminer.layout import LTLayoutContainer
from pdfminer.layout import LTLine
from pdfminer.layout import LTPage
from pdfminer.layout import LTRect
from pdfminer.layout import LTFigure
from pdfminer.layout import LTImage
from pdfminer.layout import LTCurve
from pdfminer.layout import LTChar
from pdfminer import utils
from pdfminer.utils import mult_matrix
from pdfminer.utils import apply_matrix_pt
from pdfminer.utils import Matrix, Point, Rect, PathSegment
from pdfminer.utils import open_filename
from pdfminer.pdfinterp import PDFGraphicState
from pdfminer.pdfinterp import PDFResourceManager
from pdfminer.pdfinterp import PDFTextState
from pdfminer.pdfdevice import PDFTextSeq
import unicodedata
from copy import deepcopy
import pandas as pd
from io import BytesIO
from extractor.utils.conf_loader import ConnectionInfo
from extractor.utils.logger import logger
from extractor.operators.model import VitGlyphClassifier
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from PIL import Image
from svgpathtools import parse_path
from wand.image import Image as WandImage
from wand.color import Color
import time
CHAR_CORRECTION_MAP = pd.read_excel("./resources/char_frequency.xlsx", index_col=0)
EXTERNAL_CN = ConnectionInfo("resources/config.yml")

class TJTagDevice(PDFDevice):
    cur_item: LTLayoutContainer
    ctm: Matrix
    resolve_engine: VitGlyphClassifier
    pen: TransformPen
    def __init__(
        self,
        rsrcmgr: PDFResourceManager,
        pageno: int = 1,
        laparams: Optional[LAParams] = None,
        resolve_engine: VitGlyphClassifier = None,
    ) -> None:
        PDFDevice.__init__(self, rsrcmgr)
        self.pageno = pageno
        self.laparams = laparams
        self._stack: List[LTLayoutContainer] = []
        self.result: Optional[LTPage] = None
        self.blocks = []
        self.unmapped_glyphs = {}
        self.resolve_engine = resolve_engine
    def render_string(
        self,
        textstate: "PDFTextState",
        seq: PDFTextSeq,
        ncs: PDFColorSpace,
        graphicstate: "PDFGraphicState",
    ) -> None:
        assert self.ctm is not None
        matrix = utils.mult_matrix(textstate.matrix, self.ctm)
        font = textstate.font
        fontsize = textstate.fontsize
        scaling = textstate.scaling * 0.01
        charspace = textstate.charspace * scaling
        wordspace = textstate.wordspace * scaling
        rise = textstate.rise
        assert font is not None
        if font.is_multibyte():
            wordspace = 0
        dxscale = 0.001 * fontsize * scaling
        self.blocks.append({"seq": seq, "font": font, "positions": []})
        if font.is_vertical():
            textstate.linematrix = self.render_string_vertical(
                seq,
                matrix,
                textstate.linematrix,
                font,
                fontsize,
                scaling,
                charspace,
                wordspace,
                rise,
                dxscale,
                ncs,
                graphicstate,
            )
        else:
            textstate.linematrix = self.render_string_horizontal(
                seq,
                matrix,
                textstate.linematrix,
                font,
                fontsize,
                scaling,
                charspace,
                wordspace,
                rise,
                dxscale,
                ncs,
                graphicstate,
            )

    def render_string_horizontal(
        self,
        seq: PDFTextSeq,
        matrix: Matrix,
        pos: Point,
        font: PDFFont,
        fontsize: float,
        scaling: float,
        charspace: float,
        wordspace: float,
        rise: float,
        dxscale: float,
        ncs: PDFColorSpace,
        graphicstate: "PDFGraphicState",
    ) -> Point:
        (x, y) = pos
        needcharspace = False
        for obj in seq:
            if isinstance(obj, (int, float)):
                x -= obj * dxscale
                needcharspace = True
            else:
                for cid in font.decode(obj):
                    if needcharspace:
                        x += charspace
                    x += self.render_char(
                        utils.translate_matrix(matrix, (x, y)),
                        font,
                        fontsize,
                        scaling,
                        rise,
                        cid,
                        ncs,
                        graphicstate,
                    )
                    if cid == 32 and wordspace:
                        x += wordspace
                    needcharspace = True
        return (x, y)

    def render_string_vertical(
        self,
        seq: PDFTextSeq,
        matrix: Matrix,
        pos: Point,
        font: PDFFont,
        fontsize: float,
        scaling: float,
        charspace: float,
        wordspace: float,
        rise: float,
        dxscale: float,
        ncs: PDFColorSpace,
        graphicstate: "PDFGraphicState",
    ) -> Point:
        (x, y) = pos
        needcharspace = False
        for obj in seq:
            if isinstance(obj, (int, float)):
                y -= obj * dxscale
                needcharspace = True
            else:
                for cid in font.decode(obj):
                    if needcharspace:
                        y += charspace
                    y += self.render_char(
                        utils.translate_matrix(matrix, (x, y)),
                        font,
                        fontsize,
                        scaling,
                        rise,
                        cid,
                        ncs,
                        graphicstate,
                    )
                    if cid == 32 and wordspace:
                        y += wordspace
                    needcharspace = True
        return (x, y)

    def begin_page(self, page: PDFPage, ctm: Matrix) -> None:
        (x0, y0, x1, y1) = page.mediabox
        (x0, y0) = apply_matrix_pt(ctm, (x0, y0))
        (x1, y1) = apply_matrix_pt(ctm, (x1, y1))
        mediabox = (0, 0, abs(x0 - x1), abs(y0 - y1))
        self.cur_item = LTPage(self.pageno, mediabox)

    def end_page(self, page: PDFPage) -> None:
        assert not self._stack, str(len(self._stack))
        assert isinstance(self.cur_item, LTPage), str(type(self.cur_item))
        if self.laparams is not None:
            self.cur_item.analyze(self.laparams)
        self.pageno += 1
        self.receive_layout(self.cur_item)

    def begin_figure(self, name: str, bbox: Rect, matrix: Matrix) -> None:
        self._stack.append(self.cur_item)
        self.cur_item = LTFigure(name, bbox, mult_matrix(matrix, self.ctm))

    def end_figure(self, _: str) -> None:
        fig = self.cur_item
        assert isinstance(self.cur_item, LTFigure), str(type(self.cur_item))
        self.cur_item = self._stack.pop()
        self.cur_item.add(fig)

    def render_image(self, name: str, stream: PDFStream) -> None:
        assert isinstance(self.cur_item, LTFigure), str(type(self.cur_item))
        item = LTImage(
            name,
            stream,
            (self.cur_item.x0, self.cur_item.y0, self.cur_item.x1, self.cur_item.y1),
        )
        self.cur_item.add(item)

    def paint_path(
        self,
        gstate: PDFGraphicState,
        stroke: bool,
        fill: bool,
        evenodd: bool,
        path: Sequence[PathSegment],
    ) -> None:
        """Paint paths described in section 4.4 of the PDF reference manual"""
        shape = "".join(x[0] for x in path)

        if shape[:1] != "m":
            # Per PDF Reference Section 4.4.1, "path construction operators may
            # be invoked in any sequence, but the first one invoked must be m
            # or re to begin a new subpath." Since pdfminer.six already
            # converts all `re` (rectangle) operators to their equivelent
            # `mlllh` representation, paths ingested by `.paint_path(...)` that
            # do not begin with the `m` operator are invalid.
            pass

        elif shape.count("m") > 1:
            # recurse if there are multiple m's in this shape
            for m in re.finditer(r"m[^m]+", shape):
                subpath = path[m.start(0) : m.end(0)]
                self.paint_path(gstate, stroke, fill, evenodd, subpath)

        else:
            # Although the 'h' command does not not literally provide a
            # point-position, its position is (by definition) equal to the
            # subpath's starting point.
            #
            # And, per Section 4.4's Table 4.9, all other path commands place
            # their point-position in their final two arguments. (Any preceding
            # arguments represent control points on Bézier curves.)
            raw_pts = [
                cast(Point, p[-2:] if p[0] != "h" else path[0][-2:]) for p in path
            ]
            pts = [apply_matrix_pt(self.ctm, pt) for pt in raw_pts]

            operators = [str(operation[0]) for operation in path]
            transformed_points = [
                [
                    apply_matrix_pt(self.ctm, (float(operand1), float(operand2)))
                    for operand1, operand2 in zip(operation[1::2], operation[2::2])
                ]
                for operation in path
            ]
            transformed_path = [
                cast(PathSegment, (o, *p))
                for o, p in zip(operators, transformed_points)
            ]

            if shape in {"mlh", "ml"}:
                # single line segment
                #
                # Note: 'ml', in conditional above, is a frequent anomaly
                # that we want to support.
                line = LTLine(
                    gstate.linewidth,
                    pts[0],
                    pts[1],
                    stroke,
                    fill,
                    evenodd,
                    gstate.scolor,
                    gstate.ncolor,
                    original_path=transformed_path,
                    dashing_style=gstate.dash,
                )
                self.cur_item.add(line)

            elif shape in {"mlllh", "mllll"}:
                (x0, y0), (x1, y1), (x2, y2), (x3, y3), _ = pts

                is_closed_loop = pts[0] == pts[4]
                has_square_coordinates = (
                    x0 == x1 and y1 == y2 and x2 == x3 and y3 == y0
                ) or (y0 == y1 and x1 == x2 and y2 == y3 and x3 == x0)
                if is_closed_loop and has_square_coordinates:
                    rect = LTRect(
                        gstate.linewidth,
                        (*pts[0], *pts[2]),
                        stroke,
                        fill,
                        evenodd,
                        gstate.scolor,
                        gstate.ncolor,
                        transformed_path,
                        gstate.dash,
                    )
                    self.cur_item.add(rect)
                else:
                    curve = LTCurve(
                        gstate.linewidth,
                        pts,
                        stroke,
                        fill,
                        evenodd,
                        gstate.scolor,
                        gstate.ncolor,
                        transformed_path,
                        gstate.dash,
                    )
                    self.cur_item.add(curve)
            else:
                curve = LTCurve(
                    gstate.linewidth,
                    pts,
                    stroke,
                    fill,
                    evenodd,
                    gstate.scolor,
                    gstate.ncolor,
                    transformed_path,
                    gstate.dash,
                )
                self.cur_item.add(curve)

    def render_char(
        self,
        matrix: Matrix,
        font: PDFFont,
        fontsize: float,
        scaling: float,
        rise: float,
        cid: int,
        ncs: PDFColorSpace,
        graphicstate: PDFGraphicState,
    ) -> float:
        try:
            text = font.to_unichr(cid)
            assert isinstance(text, str), str(type(text))
        except PDFUnicodeNotDefined:
            text = self.handle_undefined_char(font, cid)
        textwidth = font.char_width(cid)
        textdisp = font.char_disp(cid)
        item = LTChar(
            matrix,
            font,
            fontsize,
            scaling,
            rise,
            text,
            textwidth,
            textdisp,
            ncs,
            graphicstate,
        )
        self.cur_item.add(item)
        self.blocks[-1]["positions"].append(item)
        return item.adv

    def handle_undefined_char(self, font: PDFFont, cid: int) -> str:
        # Load the font in fonttools for resolving glyph
        try:
            font_bytes = font.fontfile.get_data()
            font_bytes_io = BytesIO(font_bytes)
            font_bytes_io.seek(0)
            font_object = TTFont(font_bytes_io)
            start = time.time()
            glyph_set = font_object.getGlyphSet()
            glyph_name = font_object.getGlyphName(cid)
            logger.debug(f"finding {glyph_name}")
            glyph_object = glyph_set.get(glyph_name)
            svg_pen = SVGPathPen(glyph_set)
            tpen = TransformPen(svg_pen,(1.0,0.0,0.0,-1.0,0.0,0.0))
            glyph_object.draw(tpen)
            if len(svg_pen._commands) < 1:
                logger.info(f"glyph with cid = {cid} doesnt have coordinates!")
                return "<?>"
            pen_movements = parse_path(svg_pen.getCommands())
            xmin,xmax,ymin,ymax = pen_movements.bbox()
            glyph_width = xmax - xmin
            glyph_height = ymax - ymin
            glyph_viewbox = f"{xmin} {ymin} {glyph_width} {glyph_height}"
            svg_str = """
            <svg viewBox="{}"  width="{}" height="{}" xmlns="http://www.w3.org/2000/svg">
            <path d="{}" />
            </svg>
            """.format(glyph_viewbox,glyph_width,glyph_height,svg_pen.getCommands())
            svg_pen._commands.clear()
            with WandImage(
                    blob=svg_str.encode('utf-8'),
                    format='svg',
                    background=Color('transparent'),
                    resolution=30,
                    width=int(round(glyph_width)),
                    height=int(round(glyph_height))
                ) as img:
                    png_img = img.make_blob("png")
                    pil_img = Image.open(BytesIO(png_img))
                    glyph_image = Image.new("RGB",pil_img.size,(255,255,255))
                    glyph_image.paste(pil_img,pil_img)
                    result,success,message = self.resolve_engine.resolve(glyph_image)
                    if not success:
                        logger.warning(f"failed to resolve cid({cid}) default value is '?'. msg={message}")
                        return "<?>"
                    end = time.time()
                    logger.info(f"unkown charactor with cid({cid}) resolved in {end-start} seconds!")
                    return result['char_value']
        except Exception as e:
            logger.error(f"an error occured while handling undefined char: {e}")
            return "<?>"
        
    def receive_layout(self, ltpage: LTPage) -> None:
        pass

    def receive_layout(self, ltpage: LTPage) -> None:
        self.result = ltpage

    def get_result(self) -> LTPage:
        assert self.result is not None
        return self.result

class Extract:
    def __init__(self,resolver):
        self.resolver = resolver

    def get_tj_blocks(self,pdf: BytesIO, page_numbers: List[int] = None) -> List:
        logger.warning("Starting PdfMiner Extraction Phase!")
        caching = True
        laparams = LAParams(detect_vertical=True, all_texts=True)
        resource_manager = PDFResourceManager(caching=caching)
        tj_blocks = []
        with open_filename(pdf, "rb") as fp:
            fp = cast(BinaryIO, fp)  # we opened in binary mode
            for page_number, page in enumerate(
                PDFPage.get_pages(fp, caching=caching, pagenos=page_numbers)
            ):

                # We have to reinitialize the device for each page
                device = TJTagDevice(resource_manager, laparams=laparams,resolve_engine=self.resolver)
                interpreter = PDFPageInterpreter(resource_manager, device)
                interpreter.process_page(page)
                blocks = device.blocks
                for block_detail in blocks:
                    if block_detail["seq"][0].hex() == "":
                        continue
                    block = block_detail["positions"]
                    if len(block) == 0:
                        continue
                    is_vertical = all(char.bbox[0] == block[0].bbox[0] for char in block)
                    text = ""
                    for char in block:
                        text += char.get_text()

                    if is_vertical:
                        min_x = min(char.bbox[0] for char in block)
                        max_x = max(char.bbox[2] for char in block)
                        min_y = min(char.bbox[1] for char in block)
                        max_y = max(char.bbox[3] + char.adv for char in block)
                    else:
                        min_x = min(char.bbox[0] for char in block)
                        max_x = max(char.bbox[2] + char.adv for char in block)
                        min_y = min(char.bbox[1] for char in block)
                        max_y = max(char.bbox[3] for char in block)

                    tj_blocks.append(
                        {
                            "page_number": page_number,
                            "page_mediabox": page.mediabox,
                            "seq": block_detail["seq"][0].hex(),
                            "positions": (
                                min_x,
                                page.mediabox[3] - max_y,
                                max_x,
                                page.mediabox[3] - min_y,
                            ),
                            "corrupted_text": text,
                        }
                    )

        return tj_blocks
    @staticmethod
    def is_rtl(char):
        bidi_class = unicodedata.bidirectional(char)

        # Right-to-left classes
        rtl_classes = {"R", "AL", "RLE", "RLO"}

        # Left-to-right classes
        ltr_classes = {"L", "LRE", "LRO"}

        if char.isdigit():
            return "NUMERIC"
        if bidi_class in rtl_classes:
            return "RTL"
        elif bidi_class in ltr_classes:
            return "LTR"
        else:
            return "NEUTRAL"

    @staticmethod
    def is_block_rtl(block: list) -> bool:
        return (
            True
            if "RTL" in [x["rtl"] for x in block[-(int(0.2 * len(block)) + 1) :]]
            else False
        )

    @staticmethod
    def normalize_text(text: str) -> str:
        char_corrected_text = []
        for char in text:
            try:
                # Locate the row where 'char' matches and get the 'alt' value
                alt_char = CHAR_CORRECTION_MAP.loc[
                    CHAR_CORRECTION_MAP["char"] == char, "alt"
                ].values[0]
            except IndexError:
                # If char is not found, use the original character
                alt_char = char
            char_corrected_text.append(str(alt_char))
        return "".join(char_corrected_text)

    def detect_text_chunk_rtl(self,tj_blocks: List):
        text_blocks = []
        for block in tj_blocks:
            corrupted_text = block["corrupted_text"]
            repaired_text_blocks = []
            for character in corrupted_text:
                latest_block = (
                    repaired_text_blocks[-1] if len(repaired_text_blocks) > 0 else None
                )
                current_character_rtl = self.is_rtl(character)

                if latest_block is not None:
                    if latest_block["rtl"] == current_character_rtl:
                        latest_block["text"] += character
                    else:
                        next_block = {"rtl": current_character_rtl, "text": character}
                        repaired_text_blocks.append(next_block)
                else:
                    next_block = {"rtl": current_character_rtl, "text": character}
                    repaired_text_blocks.append(next_block)
            text_blocks.append(repaired_text_blocks)

        reversed_text_blocks = []
        for repaired_text_blocks in text_blocks:
            repaired_text_blocks_reversed = []
            for i, block in enumerate(repaired_text_blocks):
                if block["rtl"] == "RTL":
                    repaired_text_blocks_reversed.append(
                        {"rtl": block["rtl"], "text": "".join(reversed(block["text"]))}
                    )
                elif (
                    i < len(repaired_text_blocks) - 1
                    and block["rtl"] == "NEUTRAL"
                    and repaired_text_blocks[i + 1]["rtl"] == "RTL"
                ):
                    repaired_text_blocks_reversed.append(
                        {"rtl": block["rtl"], "text": "".join(reversed(block["text"]))}
                    )
                else:
                    repaired_text_blocks_reversed.append(
                        {"rtl": block["rtl"], "text": block["text"]}
                    )
            reversed_text_blocks.append(repaired_text_blocks_reversed)
        return reversed_text_blocks

    def extract_rtl_text_blocks(self,tj_blocks: List) -> List[str]:
        rtl_chunks_detected_tj_blocks = self.detect_text_chunk_rtl(tj_blocks)
        rtl_repaired_tj_blocks = []
        for k, text_block in enumerate(rtl_chunks_detected_tj_blocks):
            text = []
            if not self.is_block_rtl(text_block):
                # text block is ltr
                for chunk in text_block:
                    text.append(chunk)
            else:
                # text is rtl
                ltr_idx = 0
                for i, chunk in enumerate(reversed(text_block)):
                    if i == 0:
                        text.append(chunk)
                        continue
                    if chunk["rtl"] == "RTL":
                        ltr_idx = 0
                        text.append(chunk)
                        continue
                    if i < len(text_block) - 1:
                        if list(reversed(text_block))[i + 1]["rtl"] == "RTL":
                            text.append(chunk)
                            ltr_idx = 0
                            continue
                    if i == len(text_block) - 1:
                        if chunk["rtl"] == "NEUTRAL":
                            text.append(chunk)
                            ltr_idx = 0
                            continue

                    if text[-1]["rtl"] == "LTR" or text[-1]["rtl"] == "NUMERIC":
                        ltr_idx += 1
                    text.insert(len(text) - ltr_idx, chunk)
            text = "".join([t["text"] for t in text])

            temp_tj_block = deepcopy(tj_blocks[k])
            temp_tj_block["text"] = text
            temp_tj_block["normalized_text"] = self.normalize_text(text)
            rtl_repaired_tj_blocks.append(temp_tj_block)
        return rtl_repaired_tj_blocks


# if __name__ == "__main__":
    # from pprint import pprint
    # import fitz
    # import io

    # doc = fitz.open("resources/sample_pdfs/9.pdf")
    # pdf_buffer = io.BytesIO()
    # doc.save(pdf_buffer)
    # pdf_buffer.seek(0)
    # tj_blocks = get_tj_blocks(pdf=pdf_buffer, page_numbers=None)
    # pprint(tj_blocks)
    # pprint(extract_rtl_text_blocks(tj_blocks))
