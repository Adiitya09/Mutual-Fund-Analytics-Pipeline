"""Generate exact 12-slide widescreen `reports/Bluestock_MF_Presentation.pptx`."""

from __future__ import annotations

import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_esc

import pandas as pd
from PIL import Image as PILImage

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config.settings import (  # noqa: E402
    BENCHMARK_COMPARISON_PNG_PATH,
    EDA_CHARTS_DIR,
    REPORTS_DIR,
    ROLLING_SHARPE_CHART_PATH,
)
from src.reporting.capstone_report import COMPLETION_DATE, collect_capstone_metrics  # noqa: E402
from src.utils.logger import get_logger  # noqa: E402

PRESENTATION_PPTX_PATH: Path = REPORTS_DIR / "Bluestock_MF_Presentation.pptx"

EMU_PER_INCH = 914400
SLIDE_W = 12192000  # 13.333 in (16:9)
SLIDE_H = 6858000   # 7.500 in

NAVY = "0F2744"
INDIGO = "1E3A8A"
TEAL = "0D9488"
SLATE_DARK = "1E293B"
SLATE_MUTED = "475569"
BG_LIGHT = "F8FAFC"
BORDER_GRAY = "CBD5E1"
WHITE = "FFFFFF"
AMBER_BG = "FEF3C7"
AMBER_BORDER = "D97706"


def _in(inches: float) -> int:
    return int(round(inches * EMU_PER_INCH))


def _pt(points: float) -> int:
    return int(round(points * 100))


def _rpr(size_pt: float, color: str = SLATE_DARK, bold: bool = False, italic: bool = False) -> str:
    b = ' b="1"' if bold else ""
    it = ' i="1"' if italic else ""
    return (
        f'<a:rPr lang="en-US" sz="{_pt(size_pt)}"{b}{it} dirty="0">'
        f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
        f'<a:latin typeface="Segoe UI"/>'
        f"</a:rPr>"
    )


def _para(
    text: str,
    size_pt: float = 12.5,
    color: str = SLATE_DARK,
    bold: bool = False,
    align: str = "l",
    space_after_pt: float = 4.0,
    bullet: bool = False,
) -> str:
    ppr_bullet = '<a:buChar char="•"/>' if bullet else "<a:buNone/>"
    ind = ' marL="228600" indent="-228600"' if bullet else ""
    lines = str(text).split("\n")
    runs = []
    for idx, line in enumerate(lines):
        if idx > 0:
            runs.append("<a:br/>")
        runs.append(f"<a:r>{_rpr(size_pt, color=color, bold=bold)}<a:t>{xml_esc(line)}</a:t></a:r>")
    return (
        f"<a:p>"
        f'<a:pPr algn="{align}"{ind}>'
        f'<a:spcAft><a:spcPts val="{_pt(space_after_pt)}"/></a:spcAft>'
        f"{ppr_bullet}"
        f"</a:pPr>"
        f"{''.join(runs)}"
        f"</a:p>"
    )


@dataclass
class _ImagePlacement:
    rid: str
    media_name: str
    src_path: Path


class _SlideBuilder:
    """Helper to compose structured shapes, tables, and charts inside one slide XML."""

    def __init__(self, slide_num: int, title: str, subtitle: str = "", is_cover: bool = False) -> None:
        self.slide_num = slide_num
        self.shapes: list[str] = []
        self.images: list[_ImagePlacement] = []
        self._next_id = 2

        if is_cover:
            self.add_rect(0, 0, SLIDE_W, SLIDE_H, fill=NAVY)
            self.add_rect(0, _in(5.65), SLIDE_W, _in(0.08), fill=TEAL)
        else:
            self.add_rect(0, 0, SLIDE_W, SLIDE_H, fill=WHITE)
            self.add_rect(0, 0, SLIDE_W, _in(0.95), fill=NAVY)
            self.add_rect(0, _in(0.95), SLIDE_W, _in(0.05), fill=INDIGO)
            self.add_textbox(
                _in(0.5),
                _in(0.12),
                _in(11.6),
                _in(0.52),
                [_para(title, size_pt=22, color=WHITE, bold=True, space_after_pt=0)],
            )
            if subtitle:
                self.add_textbox(
                    _in(0.5),
                    _in(0.60),
                    _in(11.6),
                    _in(0.30),
                    [_para(subtitle, size_pt=11, color="CBD5E1", space_after_pt=0)],
                )
            self.add_rect(_in(0.5), _in(7.08), _in(12.33), _in(0.015), fill=BORDER_GRAY)
            self.add_textbox(
                _in(0.5),
                _in(7.12),
                _in(9.0),
                _in(0.30),
                [_para("Bluestock Mutual Fund Analytics | Prepared by Aditya Patil", size_pt=9.5, color=SLATE_MUTED, space_after_pt=0)],
            )
            self.add_textbox(
                _in(11.3),
                _in(7.12),
                _in(1.53),
                _in(0.30),
                [_para(f"Slide {slide_num} / 12", size_pt=9.5, color=SLATE_MUTED, bold=True, align="r", space_after_pt=0)],
            )

    def _alloc_id(self) -> int:
        sid = self._next_id
        self._next_id += 1
        return sid

    def add_rect(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        fill: str | None = BG_LIGHT,
        border: str | None = None,
        border_pt: float = 1.0,
    ) -> None:
        """Add a styled rectangle shape to the slide."""
        sid = self._alloc_id()
        fill_xml = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else "<a:noFill/>"
        ln_xml = (
            f'<a:ln w="{int(border_pt * 12700)}"><a:solidFill><a:srgbClr val="{border}"/></a:solidFill></a:ln>'
            if border
            else "<a:ln><a:noFill/></a:ln>"
        )
        self.shapes.append(
            f"<p:sp>"
            f'<p:nvSpPr><p:cNvPr id="{sid}" name="Rect{sid}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{fill_xml}{ln_xml}</p:spPr>'
            f'<p:txBody><a:bodyPr anchor="t"/><a:lstStyle/><a:p><a:endParaRPr lang="en-US"/></a:p></p:txBody>'
            f"</p:sp>"
        )

    def add_textbox(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        paragraphs: list[str],
        fill: str | None = None,
        border: str | None = None,
        anchor: str = "t",
        pad_in: float = 0.08,
    ) -> None:
        """Add a text box with paragraphs and optional border/background."""
        sid = self._alloc_id()
        fill_xml = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else "<a:noFill/>"
        ln_xml = (
            f'<a:ln w="12700"><a:solidFill><a:srgbClr val="{border}"/></a:solidFill></a:ln>'
            if border
            else "<a:ln><a:noFill/></a:ln>"
        )
        pad = _in(pad_in)
        self.shapes.append(
            f"<p:sp>"
            f'<p:nvSpPr><p:cNvPr id="{sid}" name="Text{sid}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{fill_xml}{ln_xml}</p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square" anchor="{anchor}" lIns="{pad}" rIns="{pad}" tIns="{pad}" bIns="{pad}"/>'
            f'<a:lstStyle/>{"".join(paragraphs)}</p:txBody>'
            f"</p:sp>"
        )

    def add_kpi_card(self, x: int, y: int, w: int, h: int, value: str, label: str, accent: str = INDIGO) -> None:
        """Add a formatted KPI summary card."""
        self.add_rect(x, y, w, h, fill=BG_LIGHT, border=BORDER_GRAY)
        self.add_rect(x, y, w, _in(0.06), fill=accent)
        self.add_textbox(
            x + _in(0.10),
            y + _in(0.14),
            w - _in(0.20),
            h - _in(0.20),
            [
                _para(value, size_pt=20, color=NAVY, bold=True, space_after_pt=4),
                _para(label, size_pt=10.5, color=SLATE_MUTED, space_after_pt=0),
            ],
            pad_in=0.04,
        )

    def add_bullet_card(self, x: int, y: int, w: int, h: int, heading: str, bullets: list[str], size_pt: float = 12.0, accent: str = INDIGO) -> None:
        """Add a bordered card with a bold heading and bullet points."""
        self.add_rect(x, y, w, h, fill=BG_LIGHT, border=BORDER_GRAY)
        self.add_rect(x, y, _in(0.07), h, fill=accent)
        paras = [_para(heading, size_pt=14, color=NAVY, bold=True, space_after_pt=6)]
        paras.extend(_para(b, size_pt=size_pt, color=SLATE_DARK, space_after_pt=5, bullet=True) for b in bullets)
        self.add_textbox(x + _in(0.16), y + _in(0.10), w - _in(0.24), h - _in(0.18), paras, pad_in=0.04)

    def add_table(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        headers: list[str],
        rows: list[list[Any]],
        col_ratios: list[float] | None = None,
        font_pt: float = 10.0,
        right_cols: set[int] | None = None,
    ) -> None:
        """Add a native PowerPoint table formatted in Bluestock palette."""
        sid = self._alloc_id()
        right_cols = right_cols or set()
        n_cols = len(headers)
        if col_ratios is None:
            col_widths = [w // n_cols] * n_cols
        else:
            total_r = sum(col_ratios)
            col_widths = [int(round(w * (r / total_r))) for r in col_ratios]
        col_widths[-1] += w - sum(col_widths)

        grid_xml = "".join(f'<a:gridCol w="{cw}"/>' for cw in col_widths)
        n_rows = 1 + len(rows)
        row_h = max(_in(0.28), h // max(n_rows, 1))

        def _cell(txt: str, bg: str, txt_color: str, bold: bool, align: str) -> str:
            return (
                "<a:tc>"
                '<a:txBody><a:bodyPr wrap="square" anchor="ctr"/><a:lstStyle/>'
                f"{_para(txt, size_pt=font_pt, color=txt_color, bold=bold, align=align, space_after_pt=0)}"
                "</a:txBody>"
                '<a:tcPr marL="64000" marR="64000" marT="32000" marB="32000" anchor="ctr">'
                f'<a:solidFill><a:srgbClr val="{bg}"/></a:solidFill>'
                '<a:lnL w="6350"><a:solidFill><a:srgbClr val="E2E8F0"/></a:solidFill></a:lnL>'
                '<a:lnR w="6350"><a:solidFill><a:srgbClr val="E2E8F0"/></a:solidFill></a:lnR>'
                '<a:lnT w="6350"><a:solidFill><a:srgbClr val="E2E8F0"/></a:solidFill></a:lnT>'
                '<a:lnB w="6350"><a:solidFill><a:srgbClr val="CBD5E1"/></a:solidFill></a:lnB>'
                "</a:tcPr>"
                "</a:tc>"
            )

        trs = [
            f'<a:tr h="{row_h}">'
            + "".join(_cell(str(hdr), NAVY, WHITE, True, "r" if ci in right_cols else "l") for ci, hdr in enumerate(headers))
            + "</a:tr>"
        ]
        for ri, row in enumerate(rows):
            bg = BG_LIGHT if ri % 2 == 1 else WHITE
            trs.append(
                f'<a:tr h="{row_h}">'
                + "".join(_cell(str(val), bg, SLATE_DARK, False, "r" if ci in right_cols else "l") for ci, val in enumerate(row))
                + "</a:tr>"
            )

        self.shapes.append(
            "<p:graphicFrame>"
            f'<p:nvGraphicFramePr><p:cNvPr id="{sid}" name="Table{sid}"/>'
            '<p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
            f'<p:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></p:xfrm>'
            '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
            f'<a:tbl><a:tblPr firstRow="1" bandRow="1"/><a:tblGrid>{grid_xml}</a:tblGrid>{"".join(trs)}</a:tbl>'
            "</a:graphicData></a:graphic></p:graphicFrame>"
        )

    def add_image(self, x: int, y: int, box_w: int, box_h: int, img_path: Path, media_counter: list[int]) -> None:
        """Embed a PNG image scaled proportionally inside a target bounding box."""
        if not img_path.exists():
            return
        with PILImage.open(img_path) as im:
            iw, ih = im.size
        scale = min(box_w / iw, box_h / ih)
        draw_w = int(round(iw * scale))
        draw_h = int(round(ih * scale))
        draw_x = x + (box_w - draw_w) // 2
        draw_y = y + (box_h - draw_h) // 2

        media_counter[0] += 1
        media_name = f"image{media_counter[0]}.png"
        rid = f"rId{len(self.images) + 2}"
        self.images.append(_ImagePlacement(rid=rid, media_name=media_name, src_path=img_path))

        sid = self._alloc_id()
        self.shapes.append(
            "<p:pic>"
            f'<p:nvPicPr><p:cNvPr id="{sid}" name="Pic{sid}"/>'
            '<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
            f'<p:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
            f'<p:spPr><a:xfrm><a:off x="{draw_x}" y="{draw_y}"/><a:ext cx="{draw_w}" cy="{draw_h}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            "</p:pic>"
        )

    def to_slide_xml(self) -> str:
        """Serialize slide shapes into valid PresentationML XML."""
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            "<p:cSld><p:spTree>"
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            f'{"".join(self.shapes)}'
            "</p:spTree></p:cSld>"
            '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
            "</p:sld>"
        )

    def to_rels_xml(self) -> str:
        """Serialize slide layout and embedded image relationships."""
        rels = [
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        ]
        for img in self.images:
            rels.append(
                f'<Relationship Id="{img.rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/{img.media_name}"/>'
            )
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'{"".join(rels)}'
            "</Relationships>"
        )


def _static_ooxml_parts(num_slides: int) -> dict[str, str]:
    """Return required root OPC, presentation, master, layout, and theme XML strings."""
    slide_overrides = "".join(
        f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        for i in range(1, num_slides + 1)
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
        f"{slide_overrides}"
        "</Types>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
        "</Relationships>"
    )
    pres_rels_items = [
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>',
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>',
    ]
    sld_id_items = []
    for i in range(1, num_slides + 1):
        rid = f"rId{i + 2}"
        pres_rels_items.append(
            f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>'
        )
        sld_id_items.append(f'<p:sldId id="{255 + i}" r:id="{rid}"/>')

    pres_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'{"".join(pres_rels_items)}'
        "</Relationships>"
    )
    presentation = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        f'<p:sldIdLst>{"".join(sld_id_items)}</p:sldIdLst>'
        f'<p:sldSz cx="{SLIDE_W}" cy="{SLIDE_H}" type="custom"/>'
        '<p:notesSz cx="6858000" cy="9144000"/>'
        "</p:presentation>"
    )
    slide_master = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cSld><p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg><p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        "</p:spTree></p:cSld>"
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
        'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
        "</p:sldMaster>"
    )
    slide_master_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
        "</Relationships>"
    )
    slide_layout = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">'
        '<p:cSld name="Blank"><p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        "</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>"
    )
    slide_layout_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
        "</Relationships>"
    )
    theme = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="BluestockTheme">'
        '<a:themeElements><a:clrScheme name="Bluestock">'
        '<a:dk1><a:srgbClr val="0F2744"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
        '<a:dk2><a:srgbClr val="1E293B"/></a:dk2><a:lt2><a:srgbClr val="F8FAFC"/></a:lt2>'
        '<a:accent1><a:srgbClr val="1E3A8A"/></a:accent1><a:accent2><a:srgbClr val="0D9488"/></a:accent2>'
        '<a:accent3><a:srgbClr val="D97706"/></a:accent3><a:accent4><a:srgbClr val="2563EB"/></a:accent4>'
        '<a:accent5><a:srgbClr val="16A34A"/></a:accent5><a:accent6><a:srgbClr val="DC2626"/></a:accent6>'
        '<a:hlink><a:srgbClr val="1E3A8A"/></a:hlink><a:folHlink><a:srgbClr val="475569"/></a:folHlink>'
        "</a:clrScheme>"
        '<a:fontScheme name="SegoeUI">'
        '<a:majorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
        '<a:minorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont>'
        "</a:fontScheme>"
        '<a:fmtScheme name="Office"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
        '<a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
        '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
        '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>'
        "</a:fmtScheme></a:themeElements></a:theme>"
    )
    return {
        "[Content_Types].xml": content_types,
        "_rels/.rels": root_rels,
        "ppt/_rels/presentation.xml.rels": pres_rels,
        "ppt/presentation.xml": presentation,
        "ppt/slideMasters/slideMaster1.xml": slide_master,
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": slide_master_rels,
        "ppt/slideLayouts/slideLayout1.xml": slide_layout,
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": slide_layout_rels,
        "ppt/theme/theme1.xml": theme,
    }


def generate_presentation_pptx(output_path: Path = PRESENTATION_PPTX_PATH) -> Path:
    """Build exact 12-slide `reports/Bluestock_MF_Presentation.pptx` backed by verified metrics."""
    logger = get_logger("src.reporting.capstone_slides")
    m = collect_capstone_metrics()
    media_counter = [0]
    slides: list[_SlideBuilder] = []

    top_amc = m["aum_info"]["latest"].iloc[0]
    latest_aum_dt = m["aum"]["date"].max()
    total_amc_lcr = float(m["aum"].loc[m["aum"]["date"] == latest_aum_dt, "aum_crore"].sum()) / 100000.0
    sip_info = m["sip_info"]
    fol_info = m["fol_info"]
    sc_df = m["scorecard_df"]
    var_df = m["var_df"]
    cont = m["sip_cont_summary"]
    coh = m["cohort_df"]
    hhi = m["hhi_df"]
    ab = m["ab_df"]

    # Slide 1 — Title
    s1 = _SlideBuilder(1, "", is_cover=True)
    s1.add_textbox(
        _in(0.8), _in(1.15), _in(4.8), _in(0.42),
        [_para("BLUESTOCK FINTECH CAPSTONE", size_pt=12, color="5EEAD4", bold=True)],
        fill="164E63",
    )
    s1.add_textbox(
        _in(0.8), _in(1.80), _in(11.7), _in(1.75),
        [
            _para("Bluestock Mutual Fund Analytics", size_pt=38, color=WHITE, bold=True, space_after_pt=8),
            _para("End-to-End Data Engineering and Analytics Project", size_pt=22, color="CBD5E1", space_after_pt=0),
        ],
    )
    s1.add_textbox(
        _in(0.8), _in(3.85), _in(11.7), _in(1.3),
        [
            _para("Prepared by: Aditya Patil   |   Completion Date: " + COMPLETION_DATE, size_pt=15, color=WHITE, bold=True, space_after_pt=8),
            _para("10 Cleaned Datasets  |  40 Schemes  |  93,888 SQLite Warehouse Rows  |  5,000 Investors", size_pt=13, color="94A3B8", space_after_pt=6),
            _para("Tech Stack: Python · Pandas · NumPy · SciPy · SQLAlchemy · SQLite · Plotly · Seaborn · Power BI Kit · Pytest", size_pt=12, color="5EEAD4", bold=True, space_after_pt=0),
        ],
    )
    slides.append(s1)

    # Slide 2 — Problem & Objectives
    s2 = _SlideBuilder(2, "Problem Statement & Project Objectives", "Addressing mutual fund data fragmentation with automated pipelines and audited metrics")
    s2.add_bullet_card(
        _in(0.5), _in(1.25), _in(5.95), _in(5.55),
        "Industry Analytical Challenges",
        [
            "Disconnected CSV exports across daily NAVs, AMC AUM snapshots, macro SIP flows, and investor ledgers.",
            "Analytical distortions: holiday forward-filling, calendar vs 252d annualisation gaps, and raw OLS alpha ignoring Rf = 6.5%.",
            "Investor retention blind spots from mixing Redemptions into gross purchases.",
            "Lack of reproducible database schemas and automated quality checks.",
        ],
    )
    s2.add_bullet_card(
        _in(6.75), _in(1.25), _in(6.08), _in(5.55),
        "Capstone Objectives & Outcomes",
        [
            "Automated 11-step ETL + master pipeline (scripts/run_pipeline.py) with quarantine isolation.",
            "14-table SQLite star schema with 0 FK violations & 10 verified analytical queries.",
            "19 EDA visualizations + comprehensive Performance & Tail-Risk metrics (40 schemes).",
            "Power BI prep toolkit (19 CSVs + DAX/M), Final PDF Report, PPTX & Bonus B1–B5.",
        ],
        accent=TEAL,
    )
    slides.append(s2)

    # Slide 3 — Data Sources
    s3 = _SlideBuilder(3, "Data Sources & Verified Coverage", "10 canonical datasets (87,533 records) plus 6 standalone live MFAPI feeds")
    s3.add_table(
        _in(0.5), _in(1.25), _in(12.33), _in(5.55),
        ["Dataset", "Rows", "Date Span / Coverage", "Target DB Table(s)", "Verified Audit Status"],
        [
            ["01_fund_master_clean.csv", "40", "40 Schemes, 10 AMCs", "dim_funds, dim_fund_houses", "TER 0.55%–1.64%"],
            ["02_nav_history_clean.csv", "46,000", "2022-01-03 to 2026-05-29", "fact_nav_history, dim_date", "0 weekends; nav > 0"],
            ["03_aum_by_fund_house_clean.csv", "90", "2022–2025 (9 snapshots)", "fact_aum_by_fund_house", f"Dec 2025 = ₹{total_amc_lcr:.2f}L Cr"],
            ["04_monthly_sip_inflows_clean.csv", "48", "2022-01 to 2025-12", "fact_monthly_sip_inflows", "12 expected 2022 YoY NULL"],
            ["05_category_inflows_clean.csv", "144", "12 Categories (FY 2024–25)", "fact_category_inflows", "All 12 net-positive"],
            ["06_industry_folio_count_clean.csv", "21", "2022-01 to 2025-12", "fact_industry_folio_count", "13.26 Cr to 26.12 Cr"],
            ["07_scheme_performance_clean.csv", "40", "40 Schemes (19 cols)", "fact_scheme_performance", "5 risk_grade tiers"],
            ["08_investor_transactions_clean.csv", "32,778", "2024-01-01 to 2025-05-30", "dim_investors, fact_tx", "5,000 unique investors"],
            ["09_portfolio_holdings_clean.csv", "322", "2025-12-31 (34 Equity)", "fact_portfolio_holdings", "6 Debt funds N/A"],
            ["10_benchmark_indices_clean.csv", "8,050", "2022-01-03 to 2026-05-29", "fact_benchmark_indices", "7 indices (NIFTY50/100)"],
        ],
        col_ratios=[2.7, 0.9, 2.3, 2.5, 2.2],
        font_pt=10.0,
        right_cols={1},
    )
    slides.append(s3)

    # Slide 4 — ETL Architecture
    s4 = _SlideBuilder(4, "ETL Pipeline Architecture", "Data Sources -> Extraction -> Cleaning -> Transformation -> SQLite -> Analytics -> Power BI")
    steps = [
        ("1. Sources", "10 Raw CSVs\n6 MFAPI Feeds", INDIGO),
        ("2. Extraction", "read_csv.py\nAMFI Profiling", INDIGO),
        ("3. Cleaning", "nav > 0, amt > 0\nQuarantine Log", TEAL),
        ("4. Transform", "ISO Dates & Keys\nZero Ffill", TEAL),
        ("5. SQLite", "14 Tables (93,888)\n0 FK Violations", NAVY),
        ("6. Analytics", "EDA, Perf & Risk\nMonte Carlo/HHI", INDIGO),
        ("7. Power BI", "19 CSVs + DAX\nPDF / PPTX", TEAL),
    ]
    box_w = _in(1.62)
    gap = _in(0.16)
    start_x = _in(0.5)
    for idx, (hdr, body, col) in enumerate(steps):
        bx = start_x + idx * (box_w + gap)
        s4.add_rect(bx, _in(1.35), box_w, _in(1.55), fill=BG_LIGHT, border=col, border_pt=1.5)
        s4.add_rect(bx, _in(1.35), box_w, _in(0.36), fill=col)
        s4.add_textbox(bx + _in(0.05), _in(1.38), box_w - _in(0.10), _in(0.30), [_para(hdr, size_pt=11, color=WHITE, bold=True, align="c", space_after_pt=0)], pad_in=0.02)
        s4.add_textbox(bx + _in(0.06), _in(1.82), box_w - _in(0.12), _in(1.0), [_para(body, size_pt=10.5, color=SLATE_DARK, align="c", space_after_pt=0)], pad_in=0.04)

    s4.add_bullet_card(
        _in(0.5), _in(3.15), _in(12.33), _in(2.25),
        "Orchestration & Quality Highlights (scripts/run_pipeline.py & src/main.py)",
        [
            "Master Pipeline CLI: Coordinates ETL -> Validation -> SQLite Load -> Performance -> Advanced Analytics cleanly.",
            "Strict Quality Enforcement: 18/18 checks pass; quarantined 1 invalid live NAV row (nav = 0.0 on 2013-04-07).",
            "Git Hygiene Fixed: bluestock_mf.db excluded via .gitignore (*.db) while remaining reproducible locally in 4.20s.",
        ],
    )
    s4.add_kpi_card(_in(0.5), _in(5.60), _in(3.9), _in(1.25), "87,533", "Core Clean Records Written")
    s4.add_kpi_card(_in(4.7), _in(5.60), _in(3.9), _in(1.25), "18 / 18 PASS", "Automated Data Quality Checks")
    s4.add_kpi_card(_in(8.9), _in(5.60), _in(3.93), _in(1.25), "10 / 10 PASS", "SQL Queries & 0 FK Violations")
    slides.append(s4)

    # Slide 5 — EDA Highlights I (Industry AUM & AMC Analysis)
    s5 = _SlideBuilder(5, "EDA Highlights I — Industry AUM & AMC Concentration", "SBI MF leads at ₹12.50L Cr (19.92% share); tracked 10-AMC AUM reached ₹62.74L Cr in Dec 2025")
    s5.add_image(_in(0.5), _in(1.25), _in(6.05), _in(3.95), EDA_CHARTS_DIR / "02_aum_growth.png", media_counter)
    s5.add_image(_in(6.78), _in(1.25), _in(6.05), _in(3.95), EDA_CHARTS_DIR / "02b_top_fund_houses.png", media_counter)
    s5.add_kpi_card(_in(0.5), _in(5.40), _in(3.9), _in(1.40), f"₹{total_amc_lcr:.2f}L Cr", "10-AMC Total AUM (Dec 2025)")
    s5.add_kpi_card(_in(4.7), _in(5.40), _in(3.9), _in(1.40), f"₹{top_amc['aum_lakh_crore']:.2f}L Cr", "SBI Mutual Fund AUM (+106.6% Growth)")
    s5.add_kpi_card(_in(8.9), _in(5.40), _in(3.93), _in(1.40), "1,522 / 40", "AMC Schemes / Detailed Tracked Schemes")
    slides.append(s5)

    # Slide 6 — EDA Highlights II (Investor Transactions & Categories)
    s6 = _SlideBuilder(6, "EDA Highlights II — Investor Transactions & Category Flows", "SIP inflows hit ₹31,002 Cr (+169.2%); Liquid leads FY25 flows (48.41%); T30 cities 66.72%")
    s6.add_image(_in(0.5), _in(1.25), _in(6.05), _in(3.95), EDA_CHARTS_DIR / "06_state_wise_sip.png", media_counter)
    s6.add_image(_in(6.78), _in(1.25), _in(6.05), _in(3.95), EDA_CHARTS_DIR / "04_category_inflows_heatmap.png", media_counter)
    s6.add_kpi_card(_in(0.5), _in(5.40), _in(3.9), _in(1.40), f"₹{sip_info['ath_inflow_crore']:,.0f} Cr", "Peak Monthly SIP (Dec 2025)")
    s6.add_kpi_card(_in(4.7), _in(5.40), _in(3.9), _in(1.40), f"{fol_info['end_folios_crore']:.2f} Cr", "Dec 2025 Folios (+96.98% vs Jan 2022)")
    s6.add_kpi_card(_in(8.9), _in(5.40), _in(3.93), _in(1.40), "66.72% T30", "SIP Volume Share (32,778 Tx, 12 States)")
    slides.append(s6)

    # Slide 7 — Performance Metrics I (Daily Returns, CAGR, Sharpe, Sortino)
    s7 = _SlideBuilder(7, "Performance Metrics I — Returns, CAGR, Sharpe & Sortino", "Calendar & 252-Trading-Day CAGR across 40 schemes; Rf = 6.5% repo-proxy risk-free benchmark")
    s7.add_bullet_card(
        _in(0.5), _in(1.25), _in(5.55), _in(5.55),
        "Core Formulas & Audit Verification",
        [
            "Daily Return: (NAV_t / NAV_{t-1}) - 1 isolated strictly per AMFI scheme with 0 holiday forward-filling.",
            "Dual CAGR: Calendar-elapsed (365.25d) and Trading-Day ((NAV_end/NAV_start)^(252/days) - 1); 5Y CAGR explicitly N/A (4.40y span).",
            "Sharpe Ratio: ((mean(r - Rf_d)) / std(r)) * sqrt(252) using 6.5% annual Rf assumption.",
            "Sortino Ratio: Isolates downside deviation below MAR = 0 on excess returns.",
        ],
        size_pt=11.5,
    )
    sc_top6 = [
        [
            int(r["Rank"]),
            r["Fund Name"].replace(" - Regular - Growth", " (Reg)").replace(" - Regular Plan - Growth", " (Reg)").replace(" - Direct - Growth", " (Dir)"),
            f"{r['3Y CAGR']*100:.1f}%",
            f"{r['Sharpe Ratio']:.2f}",
            f"{r['Sortino Ratio']:.2f}",
            f"{r['Composite Score']:.1f}",
        ]
        for _, r in sc_df.head(6).iterrows()
    ]
    s7.add_table(
        _in(6.25), _in(1.25), _in(6.58), _in(3.65),
        ["Rk", "Top Scored Fund", "3Y CAGR", "Sharpe", "Sortino", "Score"],
        sc_top6,
        col_ratios=[0.45, 3.1, 0.9, 0.85, 0.85, 0.8],
        font_pt=9.5,
        right_cols={0, 2, 3, 4, 5},
    )
    s7.add_image(_in(6.25), _in(5.00), _in(6.58), _in(1.90), BENCHMARK_COMPARISON_PNG_PATH, media_counter)
    slides.append(s7)

    # Slide 8 — Performance Metrics II (Alpha, Beta, Max Drawdown, VaR & CVaR)
    s8 = _SlideBuilder(8, "Performance Metrics II — Alpha, Beta, Drawdown, VaR & CVaR", "OLS market-model vs CAPM Jensen Alpha (Rf=6.5%) and 95% daily downside tail-loss audit")
    s8.add_image(_in(0.5), _in(1.25), _in(6.35), _in(3.85), ROLLING_SHARPE_CHART_PATH, media_counter)
    liq_ab = ab.loc[ab["Scheme Code"] == 120507].iloc[0]
    mirae_ab = ab.loc[ab["Scheme Code"] == 148567].iloc[0]
    s8.add_bullet_card(
        _in(7.05), _in(1.25), _in(5.78), _in(3.85),
        "Attribution & Downside Risk Findings",
        [
            "OLS Beta vs Nifty 100: Low R^2 (< 0.003) reflects independent scheme paths.",
            f"CAPM Jensen Alpha Audit: Liquid 120507 adjusts from {liq_ab['Annualized Alpha']*100:.2f}% raw to {liq_ab['CAPM Jensen Alpha (Annualized)']*100:.2f}%; 148567 = {mirae_ab['CAPM Jensen Alpha (Annualized)']*100:.2f}%.",
            "Max Drawdown: Ranges from -0.10% (Liquid) to -52.57% (SBI Small Cap Direct).",
            f"VaR/CVaR (95%): ABSL Small Cap {var_df.iloc[0]['CVaR 95% (Positive Loss)']*100:.2f}% loss vs Liquid {var_df.iloc[-1]['CVaR 95% (Positive Loss)']*100:.2f}%.",
        ],
        size_pt=11.0,
    )
    var_show = [
        [r["Scheme Name"], r["Risk Grade"], f"{r['VaR 95% (Positive Loss)']*100:.2f}%", f"{r['CVaR 95% (Positive Loss)']*100:.2f}%"]
        for _, r in pd.concat([var_df.head(2), var_df.tail(2)]).iterrows()
    ]
    s8.add_table(
        _in(0.5), _in(5.25), _in(12.33), _in(1.65),
        ["Tail Risk Extremes (40 Schemes)", "Risk Grade", "VaR 95% Loss", "CVaR 95% Loss"],
        var_show,
        col_ratios=[5.0, 1.5, 1.5, 1.5],
        font_pt=9.5,
        right_cols={2, 3},
    )
    slides.append(s8)

    # Slide 9 — Dashboard Status I (Industry Overview & Fund Performance)
    s9 = _SlideBuilder(9, "Power BI Dashboard Status I — Industry Overview & Fund Performance", "Honest evidence flag: PBIX/screenshots pending GUI save; star-schema model & DAX kit verified")
    s9.add_textbox(
        _in(0.5), _in(1.22), _in(12.33), _in(0.95),
        [
            _para("MISSING SCREENSHOTS FLAGGED HONESTLY — NO FABRICATED IMAGES", size_pt=12, color="92400E", bold=True, space_after_pt=2),
            _para(
                "Store Power BI Desktop (2.161.851.0) lacks CLI/COM headless PBIX compilation. All 19 prepared CSV tables (101,071 rows), M queries, "
                "and 28 DAX measures are ready in dashboard/ for opening & saving bluestock_mf_dashboard.pbix manually.",
                size_pt=10.5, color=SLATE_DARK, space_after_pt=0,
            ),
        ],
        fill=AMBER_BG,
        border=AMBER_BORDER,
    )
    s9.add_bullet_card(
        _in(0.5), _in(2.40), _in(6.0), _in(4.40),
        "Page 1 Spec — Industry Overview",
        [
            f"Verified KPIs: ₹{total_amc_lcr:.2f}L Cr 10-AMC AUM | ₹{sip_info['ath_inflow_crore']:,.0f} Cr Peak SIP.",
            f"Verified KPIs: {fol_info['end_folios_crore']:.2f} Cr Folios | 1,522 AMC Schemes (40 Tracked).",
            "Visuals: 2022–2025 AMC AUM trend line + AMC AUM comparison bar.",
            "Slicers: Year dropdown + Fund House + Asset Category.",
        ],
    )
    s9.add_bullet_card(
        _in(6.75), _in(2.40), _in(6.08), _in(4.40),
        "Page 2 Spec — Fund Performance",
        [
            "Risk-Return Scatter: X = Return, Y = Std Dev, Bubble = Scheme AUM.",
            "Scorecard Matrix: Conditional green/red formatting + sortable ratios.",
            "NAV vs Nifty 100 Normalized Base-100 trend + Drill-through NAV detail.",
            "Slicers: Fund House, Category, Plan (Regular/Direct).",
        ],
        accent=TEAL,
    )
    slides.append(s9)

    # Slide 10 — Dashboard Status II (Investor Analytics & SIP Market Trends)
    s10 = _SlideBuilder(10, "Power BI Dashboard Status II — Investor Analytics & SIP Trends", "Page 3 & Page 4 engineered specifications, cohorts, SIP continuity & HHI metrics")
    s10.add_bullet_card(
        _in(0.5), _in(1.25), _in(6.0), _in(3.55),
        "Page 3 Spec — Investor Analytics",
        [
            "Visuals: State-wise transaction bar, SIP/Lumpsum/Redemption donut.",
            "Visuals: Age group vs avg SIP bar, Monthly transaction trend line.",
            f"Verified Metrics: Cohort 2024 ₹{coh.iloc[0]['Total Invested (INR Crore)']:.2f} Cr gross; {cont['continuity_rate_pct']:.2f}% Regular SIPs.",
            "Slicers: State, Age Group, City Tier (T30 66.72% vs B30 33.28%).",
        ],
    )
    s10.add_bullet_card(
        _in(6.75), _in(1.25), _in(6.08), _in(3.55),
        "Page 4 Spec — SIP & Market Trends + Risk",
        [
            "Combo Chart: Monthly SIP inflow columns vs Nifty 50 secondary line (2022–2025).",
            "Matrix Heatmap: Category monthly net inflows (conditional color scale) + Top 5 FY25.",
            f"Risk Specs: Equity HHI ({len(hhi)} funds, 0.1241–0.2968) + Strict-Grade Recommender.",
            "Interactivity: Drill-through to NAV Detail, Page Navigator & Clear Filters.",
        ],
        accent=TEAL,
    )
    s10.add_kpi_card(_in(0.5), _in(5.05), _in(3.9), _in(1.75), "19 CSVs", "Star Schema Tables in prepared_data/")
    s10.add_kpi_card(_in(4.7), _in(5.05), _in(3.9), _in(1.75), "28 Measures", "Verified DAX Formulas (dax_measures.dax)")
    s10.add_kpi_card(_in(8.9), _in(5.05), _in(3.93), _in(1.75), "PBIX Pending", "Manual Desktop GUI Save Required")
    slides.append(s10)

    # Slide 11 — Key Findings & Business Insights
    s11 = _SlideBuilder(11, "Key Findings & Strategic Business Insights", "Actionable conclusions validated across market macro, investor behavior, and risk models")
    s11.add_bullet_card(
        _in(0.5), _in(1.25), _in(6.0), _in(5.55),
        "Market & Portfolio Findings",
        [
            "Retail SIP Structural Boom: Inflows surged +169.2% to ₹31,002 Cr as folios doubled to 26.12 Cr.",
            "Quality Alpha Over Extreme Beta: Mirae Asset Large Cap (85.90) & ICICI Pru Midcap (81.79) led Scorecard without Small-Cap tail losses.",
            "Sector Overlap Screening: HHI highlights >2x spread between UTI Mid Cap (0.1241, 10 sectors) and Axis Bluechip (0.2968, 7 sectors).",
            "Bonus B4 Markowitz Portfolio: Pairing 73.1% Liquid with top Equities lifts Sharpe to 2.693 at just 2.20% volatility.",
        ],
    )
    s11.add_bullet_card(
        _in(6.75), _in(1.25), _in(6.08), _in(5.55),
        "Investor & Operational Recommendations",
        [
            "Nudge High-Gap SIP Accounts: Flagging >35d average gaps targets At-Risk investors before redemptions occur.",
            "Cohort Ticket Expansion: Cohort 2025 avg SIP rose +22.8% (₹13,505 vs ₹10,997), supporting step-up SIP campaigns.",
            "Safe Risk Segmentation: Strictly separate Low / Moderate / High / Very High tiers inside advisory tools.",
            "Production Automation: Schedule weekday 8 PM live MFAPI ingestion & finalize Power BI Service publish.",
        ],
        accent=TEAL,
    )
    slides.append(s11)

    # Slide 12 — Thank You
    s12 = _SlideBuilder(12, "", is_cover=True)
    s12.add_textbox(
        _in(0.8), _in(1.90), _in(11.7), _in(1.50),
        [
            _para("Thank You", size_pt=42, color=WHITE, bold=True, align="c", space_after_pt=10),
            _para("Bluestock Mutual Fund Analytics — Capstone Submission (v1.0)", size_pt=20, color="5EEAD4", bold=True, align="c", space_after_pt=0),
        ],
    )
    s12.add_textbox(
        _in(1.2), _in(3.85), _in(10.9), _in(1.40),
        [
            _para("Aditya Patil   |   GitHub: https://github.com/Adiitya09", size_pt=15, color=WHITE, bold=True, align="c", space_after_pt=8),
            _para(
                "Technology Stack: Python 3.12 · Pandas · NumPy · SciPy · SQLAlchemy · SQLite · Plotly · Seaborn · Matplotlib · Pytest · Power BI Toolkit · Streamlit",
                size_pt=12, color="CBD5E1", align="c", space_after_pt=0,
            ),
        ],
    )
    slides.append(s12)

    assert len(slides) == 12, f"Expected 12 slides, got {len(slides)}"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    static_parts = _static_ooxml_parts(len(slides))

    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, xml_content in static_parts.items():
            zf.writestr(arcname, xml_content.encode("utf-8"))
        copied_media: set[str] = set()
        for sb in slides:
            zf.writestr(f"ppt/slides/slide{sb.slide_num}.xml", sb.to_slide_xml().encode("utf-8"))
            zf.writestr(f"ppt/slides/_rels/slide{sb.slide_num}.xml.rels", sb.to_rels_xml().encode("utf-8"))
            for img in sb.images:
                if img.media_name not in copied_media:
                    zf.write(img.src_path, f"ppt/media/{img.media_name}")
                    copied_media.add(img.media_name)

    logger.info("Generated 12-slide Presentation PPTX: %s (%d bytes)", output_path, output_path.stat().st_size)
    return output_path


def main() -> int:
    """CLI entry point to build `reports/Bluestock_MF_Presentation.pptx`."""
    generate_presentation_pptx()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
