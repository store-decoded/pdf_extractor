import re

import requests
from io import BytesIO
from typing import Union
import fitz
from fontTools.ttLib import TTFont
from PIL import Image
from wand.color import Color
from wand.image import Image as WandImage
from extractor.operators.toolbox import (
    glyph_to_svg_code,
    crop_svg,
    update_tounicode_mapping,
    old_update_tounicode_mapping,
    load_document_font,
    extract_font_glyph_details,
)
from extractor.utils.logger import logger
from extractor.utils.conf_loader import ConnectionInfo
from extractor.operators.model import ViTForImageClassification
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from PIL import Image
from svgpathtools import parse_path
from wand.image import Image as WandImage
from wand.color import Color
import time
def repair_pdf(document: fitz.Document,resolver:ViTForImageClassification) -> Union[fitz.Document, None]:

    # For every page
    for doc_page_font in document.get_page_fonts(pno=0, full=True):
        try:
            (
                font_obj_id,
                font_type,
                font_subtype,
                font_name,
                font_resource_id,
                font_encoding,
                font_flags,
            ) = doc_page_font
            
            # logger.info(font_name,font_obj_id)
            # Load the document font based on the font object ID
            doc_page_font_content = load_document_font(
                document=document, font_obj_id=font_obj_id,raw=False
            )

            reversed_glyph_order = {x: i for i, x in enumerate(doc_page_font_content.getGlyphOrder())}

            # Load cmap and other stuff
            doc_page_font_glyph_details,success = extract_font_glyph_details(
                font=doc_page_font_content, font_name=font_name
            )
            if not success:
                logger.error('Failed to access font content (skipping...)')
                continue
            glyph_set = doc_page_font_content.getGlyphSet()
        except Exception as fail:
            logger.error(f'failed to repair font {font_name} | {fail}')
            continue
        svg_pen = SVGPathPen(glyph_set)
        tpen = TransformPen(svg_pen,(1.0,0.0,0.0,-1.0,0.0,0.0))
        for glyph_name in doc_page_font_glyph_details["unmapped_glyphs"]:
            try:
                glyph_object = glyph_set.get(glyph_name)
                glyph_object.draw(tpen)
                if len(svg_pen._commands) < 1:
                    logger.warning(f"glyph with name = {glyph_name} doesnt have coordinates and unmapped!")
                    resolved_character = "<?>"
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
                        result,success,message = resolver.resolve(glyph_image)
                        if not success:
                            logger.warning(f"failed to resolve ({glyph_name}) default value is '?'. msg={message}")
                            resolved_character = "<?>"
                resolved_character =  result['char_value']
                related_key = f"{reversed_glyph_order.get(glyph_name,len(doc_page_font_content.getGlyphOrder())+1):#06x}".replace("0x", "")
                doc_page_font_glyph_details["cmap_unicde_mapping"][related_key] = "0x" + hex(ord(resolved_character)).replace("0x", "").zfill(
                    4
                )
            except Exception as e:
                logger.error(f"an error occured while handling unmapped glyphs: {e}")
                resolved_character = "<?>"

        try:
            # Sort the shit
            doc_page_font_cmap_unicde_mapping_sorted = sorted(
                doc_page_font_glyph_details["cmap_unicde_mapping"].items()
            )
            doc_page_font_generated_to_unicode_mapping = ["beginbfchar"] + [
                f'<{k.upper()}> <{v.replace("0x","").zfill(4).upper()}>'
                for k, v in doc_page_font_cmap_unicde_mapping_sorted
            ]

            document = old_update_tounicode_mapping(
                document=document,
                page_number=0,
                font_name=font_name,
                new_mappings=doc_page_font_generated_to_unicode_mapping,
            )
        except:
            logger.critical("PDF HAS NOT BEEN REPAIRED (bad font type)")
    return document


# if __name__ == "__main__":
#     doc = fitz.open("sample_pdfs/11.pdf")
#     repaired_pdf = repair_pdf(document=doc)
#     repaired_pdf.save("repaired.pdf")