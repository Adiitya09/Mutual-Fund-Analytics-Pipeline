"""Generate 15-slide widescreen `reports/Presentation.pptx` using valid OOXML."""

from __future__ import annotations

import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_esc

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
from src.reporting.capstone_report import collect_capstone_metrics  # noqa: E402

PRESENTATION_PPTX_PATH: Path = REPORTS_DIR / "Presentation.pptx"

EMU_PER_INCH = 914400
SLIDE_W = 12192000  # 13.333 in (16:9)
SLIDE_H = 6858000   # 7.500 in

NAVY = "0F2744"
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
    size_pt: float = 13.0,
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
    """Helper to compose clean elements inside one PPTX slide XML."""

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
            self.add_rect(0, _in(0.95), SLIDE_W, _in(0.05), fill=TEAL)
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
            # Footer
            self.add_rect(_in(0.5), _in(7.08), _in(12.33), _in(0.015), fill=BORDER_GRAY)
            self.add_textbox(
                _in(0.5),
                _in(7.12),
                _in(9.0),
                _in(0.30),
                [_para("Bluestock Mutual Fund Analytics · Capstone Presentation", size_pt=9.5, color=SLATE_MUTED, space_after_pt=0)],
            )
            self.add_textbox(
                _in(11.3),
                _in(7.12),
                _in(1.53),
                _in(0.30),
                [_para(f"Slide {slide_num} / 15", size_pt=9.5, color=SLATE_MUTED, bold=True, align="r", space_after_pt=0)],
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
        sid = self._alloc_id()
        fill_xml = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else "<a:noFill/>"
        ln_xml = (
            f'<a:ln w="{int(border_pt * 12700)}"><a:solidFill><a:srgbClr val="{border}"/></a:solidFill></a:ln>'
            if border
            else "<a:ln><a:noFill/></a:ln>"
        )
        self.shapes.append(
            f'<p:sp>'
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
        sid = self._alloc_id()
        fill_xml = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else "<a:noFill/>"
        ln_xml = (
            f'<a:ln w="12700"><a:solidFill><a:srgbClr val="{border}"/></a:solidFill></a:ln>'
            if border
            else "<a:ln><a:noFill/></a:ln>"
        )
        pad = _in(pad_in)
        self.shapes.append(
            f'<p:sp>'
            f'<p:nvSpPr><p:cNvPr id="{sid}" name="Text{sid}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{fill_xml}{ln_xml}</p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square" anchor="{anchor}" lIns="{pad}" rIns="{pad}" tIns="{pad}" bIns="{pad}"/>'
            f'<a:lstStyle/>{"".join(paragraphs)}</p:txBody>'
            f"</p:sp>"
        )

    def add_kpi_card(self, x: int, y: int, w: int, h: int, value: str, label: str, accent: str = TEAL) -> None:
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

    def add_bullet_card(self, x: int, y: int, w: int, h: int, heading: str, bullets: list[str], size_pt: float = 12.5) -> None:
        self.add_rect(x, y, w, h, fill=BG_LIGHT, border=BORDER_GRAY)
        self.add_rect(x, y, _in(0.07), h, fill=TEAL)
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
        sid = self._alloc_id()
        right_cols = right_cols or set()
        n_cols = len(headers)
        if col_ratios is None:
            col_widths = [w // n_cols] * n_cols
        else:
            s = sum(col_ratios)
            col_widths = [int(round(w * (r / s))) for r in col_ratios]
        col_widths[-1] += w - sum(col_widths)

        grid_xml = "".join(f'<a:gridCol w="{cw}"/>' for cw in col_widths)
        n_rows = 1 + len(rows)
        row_h = max(_in(0.28), h // max(n_rows, 1))

        def _cell(txt: str, bg: str, txt_color: str, bold: bool, align: str) -> str:
            return (
                f"<a:tc>"
                f'<a:txBody><a:bodyPr wrap="square" anchor="ctr"/><a:lstStyle/>'
                f"{_para(txt, size_pt=font_pt, color=txt_color, bold=bold, align=align, space_after_pt=0)}"
                f"</a:txBody>"
                f'<a:tcPr marL="64000" marR="64000" marT="32000" marB="32000" anchor="ctr">'
                f'<a:solidFill><a:srgbClr val="{bg}"/></a:solidFill>'
                f'<a:lnL w="6350"><a:solidFill><a:srgbClr val="E2E8F0"/></a:solidFill></a:lnL>'
                f'<a:lnR w="6350"><a:solidFill><a:srgbClr val="E2E8F0"/></a:solidFill></a:lnR>'
                f'<a:lnT w="6350"><a:solidFill><a:srgbClr val="E2E8F0"/></a:solidFill></a:lnT>'
                f'<a:lnB w="6350"><a:solidFill><a:srgbClr val="CBD5E1"/></a:solidFill></a:lnB>'
                f"</a:tcPr>"
                f"</a:tc>"
            )

        trs = []
        hdr_cells = "".join(
            _cell(str(hdr), NAVY, WHITE, True, "r" if ci in right_cols else "l")
            for ci, hdr in enumerate(headers)
        )
        trs.append(f'<a:tr h="{row_h}">{hdr_cells}</a:tr>')

        for ri, row in enumerate(rows):
            bg = BG_LIGHT if ri % 2 == 1 else WHITE
            r_cells = "".join(
                _cell(str(val), bg, SLATE_DARK, False, "r" if ci in right_cols else "l")
                for ci, val in enumerate(row)
            )
            trs.append(f'<a:tr h="{row_h}">{r_cells}</a:tr>')

        self.shapes.append(
            f'<p:graphicFrame>'
            f'<p:nvGraphicFramePr><p:cNvPr id="{sid}" name="Table{sid}"/>'
            f'<p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
            f'<p:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></p:xfrm>'
            f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
            f'<a:tbl><a:tblPr firstRow="1" bandRow="1"/><a:tblGrid>{grid_xml}</a:tblGrid>{"".join(trs)}</a:tbl>'
            f"</a:graphicData></a:graphic></p:graphicFrame>"
        )

    def add_image(self, x: int, y: int, box_w: int, box_h: int, img_path: Path, media_counter: list[int]) -> None:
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
            f'<p:pic>'
            f'<p:nvPicPr><p:cNvPr id="{sid}" name="Pic{sid}"/>'
            f'<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
            f'<p:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
            f'<p:spPr><a:xfrm><a:off x="{draw_x}" y="{draw_y}"/><a:ext cx="{draw_w}" cy="{draw_h}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f"</p:pic>"
        )

    def to_slide_xml(self) -> str:
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            "<p:cSld><p:spTree>"
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            "<p:grpSpPr><a:xfrm><a:off x=\"0\" y=\"0\"/><a:ext cx=\"0\" cy=\"0\"/>"
            "<a:chOff x=\"0\" y=\"0\"/><a:chExt cx=\"0\" cy=\"0\"/></a:xfrm></p:grpSpPr>"
            f'{"".join(self.shapes)}'
            "</p:spTree></p:cSld>"
            '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
            "</p:sld>"
        )

    def to_rels_xml(self) -> str:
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
        "<p:cSld><p:bg><p:bgRef idx=\"1001\"><a:schemeClr val=\"bg1\"/></p:bgRef></p:bg><p:spTree>"
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        "<p:grpSpPr><a:xfrm><a:off x=\"0\" y=\"0\"/><a:ext cx=\"0\" cy=\"0\"/>"
        "<a:chOff x=\"0\" y=\"0\"/><a:chExt cx=\"0\" cy=\"0\"/></a:xfrm></p:grpSpPr>"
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
        "<p:grpSpPr><a:xfrm><a:off x=\"0\" y=\"0\"/><a:ext cx=\"0\" cy=\"0\"/>"
        "<a:chOff x=\"0\" y=\"0\"/><a:chExt cx=\"0\" cy=\"0\"/></a:xfrm></p:grpSpPr>"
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
        "<a:themeElements><a:clrScheme name=\"Bluestock\">"
        '<a:dk1><a:srgbClr val="0F2744"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
        '<a:dk2><a:srgbClr val="1E293B"/></a:dk2><a:lt2><a:srgbClr val="F8FAFC"/></a:lt2>'
        '<a:accent1><a:srgbClr val="0D9488"/></a:accent1><a:accent2><a:srgbClr val="0F2744"/></a:accent2>'
        '<a:accent3><a:srgbClr val="D97706"/></a:accent3><a:accent4><a:srgbClr val="2563EB"/></a:accent4>'
        '<a:accent5><a:srgbClr val="16A34A"/></a:accent5><a:accent6><a:srgbClr val="DC2626"/></a:accent6>'
        '<a:hlink><a:srgbClr val="0D9488"/></a:hlink><a:folHlink><a:srgbClr val="475569"/></a:folHlink>'
        "</a:clrScheme>"
        "<a:fontScheme name=\"SegoeUI\">"
        '<a:majorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
        '<a:minorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont>'
        "</a:fontScheme>"
        "<a:fmtScheme name=\"Office\"><a:fillStyleLst><a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill></a:fillStyleLst>"
        "<a:lnStyleLst><a:ln w=\"9525\"><a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill></a:ln></a:lnStyleLst>"
        "<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>"
        "<a:bgFillStyleLst><a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill></a:bgFillStyleLst>"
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
    """Build 15-slide `reports/Presentation.pptx` backed by verified capstone outputs."""
    m = collect_capstone_metrics()
    media_counter = [0]
    slides: list[_SlideBuilder] = []

    top_amc = m["aum_info"]["latest"].iloc[0]
    sip_info = m["sip_info"]
    fol_info = m["fol_info"]
    top_sc = m["scorecard_df"]
    top_var = m["var_df"]
    cont = m["sip_cont_summary"]
    coh = m["cohort_df"]
    hhi = m["hhi_df"]
    ab = m["ab_df"]

    # Slide 1: Title slide
    s1 = _SlideBuilder(1, "", is_cover=True)
    s1.add_textbox(
        _in(0.8), _in(1.2), _in(5.2), _in(0.4),
        [_para("BLUESTOCK FINTECH CAPSTONE", size_pt=12, color=TEAL, bold=True)],
        fill="164E63",
    )
    s1.add_textbox(
        _in(0.8), _in(1.85), _in(11.7), _in(1.7),
        [
            _para("Mutual Fund Analytics Pipeline", size_pt=38, color=WHITE, bold=True, space_after_pt=6),
            _para("Quantitative Performance, Tail Risk & Investor Intelligence", size_pt=22, color="CBD5E1", space_after_pt=0),
        ],
    )
    s1.add_textbox(
        _in(0.8), _in(4.1), _in(11.7), _in(1.1),
        [
            _para("40 Mutual Fund Schemes  |  10 Cleaned Datasets  |  93,888 SQLite Warehouse Rows  |  5,000 Investors", size_pt=14, color="94A3B8", space_after_pt=6),
            _para("End-to-End Pipeline: Python · Pandas · SciPy · SQLAlchemy · SQLite · Plotly · Seaborn · Pytest", size_pt=13, color=TEAL, bold=True, space_after_pt=0),
        ],
    )
    s1.add_textbox(
        _in(0.8), _in(6.05), _in(11.7), _in(0.6),
        [_para("Repository: Bluestock-Mutual-Fund-Analytics   |   Verified Deliverables D1–D7 & Quantitative Risk Modules", size_pt=12, color="CBD5E1")],
    )
    slides.append(s1)

    # Slide 2: Project Overview
    s2 = _SlideBuilder(2, "Project Overview", "Full-lifecycle mutual fund data engineering and analytics architecture")
    s2.add_kpi_card(_in(0.5), _in(1.25), _in(2.9), _in(1.25), "40 Schemes", "Across 10 Leading Indian AMCs")
    s2.add_kpi_card(_in(3.65), _in(1.25), _in(2.9), _in(1.25), "93,888 Rows", "14-Table Star Schema + 3 Views")
    s2.add_kpi_card(_in(6.80), _in(1.25), _in(2.9), _in(1.25), "19+2 Charts", "High-DPI EDA & Quantitative Visuals")
    s2.add_kpi_card(_in(9.95), _in(1.25), _in(2.88), _in(1.25), "18 / 18 PASS", "Data Quality & 0 FK Violations")
    s2.add_bullet_card(
        _in(0.5), _in(2.75), _in(6.0), _in(4.0),
        "Core Engineering Modules",
        [
            "D1 ETL Pipeline: Automated 11-step workflow with quarantine logging.",
            "D2 SQLite Warehouse: SQLAlchemy loader, strict FK pragmas & 10 SQL queries.",
            "D3 EDA Notebook: 19 charts examining AUM, SIPs, flows, demographics & sectors.",
            "D4 Performance Analytics: CAGR, Sharpe, Sortino, OLS Alpha/Beta & Drawdown.",
        ],
    )
    s2.add_bullet_card(
        _in(6.75), _in(2.75), _in(6.08), _in(4.0),
        "Risk, Intelligence & Capstone Deliverables",
        [
            "D5 Power BI Toolkit: 19 prepared CSVs, DAX library, M script & layout spec.",
            "D6 Advanced Analytics: VaR/CVaR, Rolling Sharpe, Cohorts, SIP Continuity & HHI.",
            "Recommender Engine: Rule-based Top-3 matching strictly within Risk Grade.",
            "D7 Executive Reporting: Verified Final PDF Report & 15-Slide Presentation.",
        ],
    )
    slides.append(s2)

    # Slide 3: Problem Statement & Objectives
    s3 = _SlideBuilder(3, "Problem Statement & Objectives", "Bridging fragmented mutual fund telemetry into audited investment intelligence")
    s3.add_bullet_card(
        _in(0.5), _in(1.30), _in(5.9), _in(5.45),
        "Industry Challenges Addressed",
        [
            "Disparate Feeds: Daily NAV curves, AMFI macro SIP/folio snapshots, and transaction logs live in unlinked CSV files.",
            "Metric Pitfalls: Calendar vs. 252-day annualisation, forward-filled holiday bias, and mixing AMC vs. scheme AUM.",
            "Unadjusted Alpha Leakage: Raw regression intercepts overstate riskless Liquid alpha when Rf = 6.5% is omitted.",
            "Retail Drop-Off Blindness: Need reliable SIP continuity gaps and redemption-excluded cohort sizing.",
        ],
    )
    s3.add_bullet_card(
        _in(6.75), _in(1.30), _in(6.08), _in(5.45),
        "Capstone Engineering Objectives",
        [
            "Enforce strict schema & domain validation (NAV > 0, TER 0.1%–2.5%, positive cashflows) with rejection quarantine.",
            "Warehouse clean facts & dimensions into bluestock_mf.db via SQLAlchemy with 0 referential orphans.",
            "Standardize risk-adjusted ranking (0–100 Composite Scorecard) and historical tail-risk quantification (VaR/CVaR).",
            "Maintain complete transparency: document missing 5Y history (4.40-yr span) and tooling constraints openly.",
        ],
    )
    slides.append(s3)

    # Slide 4: Dataset Overview
    s4 = _SlideBuilder(4, "Dataset Overview", "10 canonical datasets (87,533 source rows) across market, macro & investor ledgers")
    s4.add_table(
        _in(0.5), _in(1.25), _in(12.33), _in(5.5),
        ["Dataset", "Clean Rows", "Date Span / Coverage", "Target DB Table(s)", "Rejection Audit"],
        [
            ["01_fund_master_clean.csv", "40", "40 Schemes, 10 AMCs", "dim_funds, dim_fund_houses", "0 rejected"],
            ["02_nav_history_clean.csv", "46,000", "2022-01-03 to 2026-05-29", "fact_nav_history, dim_date", "0 rejected (0 wknds)"],
            ["03_aum_by_fund_house_clean.csv", "90", "2022–2025 (9 snapshots)", "fact_aum_by_fund_house", "0 rejected"],
            ["04_monthly_sip_inflows_clean.csv", "48", "2022-01 to 2025-12", "fact_monthly_sip_inflows", "12 expected 2022 YoY NULL"],
            ["05_category_inflows_clean.csv", "144", "12 Categories (FY 2024–25)", "fact_category_inflows", "0 rejected"],
            ["06_industry_folio_count_clean.csv", "21", "2022-01 to 2025-12", "fact_industry_folio_count", "0 rejected"],
            ["07_scheme_performance_clean.csv", "40", "40 Schemes (19 cols)", "fact_scheme_performance", "0 rejected"],
            ["08_investor_transactions_clean.csv", "32,778", "2024-01-01 to 2025-05-30", "dim_investors, fact_tx", "5,000 unique investors"],
            ["09_portfolio_holdings_clean.csv", "322", "34 Equity funds (2025-12-31)", "fact_portfolio_holdings", "6 Debt funds N/A"],
            ["10_benchmark_indices_clean.csv", "8,050", "7 Benchmarks x 1,150 dates", "fact_benchmark_indices", "NIFTY50 & NIFTY100"],
        ],
        col_ratios=[2.7, 1.1, 2.3, 2.5, 2.0],
        font_pt=10.0,
        right_cols={1},
    )
    slides.append(s4)

    # Slide 5: ETL Pipeline Architecture
    s5 = _SlideBuilder(5, "ETL Pipeline Architecture", "Repeatable, idempotent 11-step automation via scripts/etl_pipeline.py & src/main.py")
    s5.add_bullet_card(
        _in(0.5), _in(1.25), _in(6.0), _in(4.1),
        "Pipeline Execution Flow",
        [
            "Steps 1–2: Extract 10 CSVs via pathlib.Path & inspect nulls/duplicates.",
            "Steps 3–5: Clean types/dates, validate bounds & quarantine invalid live NAVs.",
            "Steps 6–7: Execute sql/schema.sql & load SQLite via SQLAlchemy to_sql().",
            "Steps 8–9: Run 18 Data Quality checks & 10 SQL query validations.",
            "Steps 10–11: Write audit Markdown reports & Day 3 scorecard metrics (4.20s).",
        ],
    )
    s5.add_bullet_card(
        _in(6.75), _in(1.25), _in(6.08), _in(4.1),
        "Data Quality & Governance Controls",
        [
            "Strict Positivity: Enforces nav > 0 and amount_inr > 0 across ledgers.",
            "Expense Ratio Guard: Enforces SEBI-consistent range 0.1% to 2.5%.",
            "Holiday Integrity: 0 weekend rows; returns never forward-fill holidays.",
            "Live NAV Quarantine: Isolated nav=0.0 row (2013-04-07, AMFI 120503).",
            "Git Hygiene: Added *.db to .gitignore & untracked bluestock_mf.db.",
        ],
    )
    s5.add_kpi_card(_in(0.5), _in(5.6), _in(3.85), _in(1.2), "87,533", "Core Clean Records Processed")
    s5.add_kpi_card(_in(4.65), _in(5.6), _in(3.85), _in(1.2), "1 Row Quarantined", "live_nav_rejected.csv (nav = 0.0)")
    s5.add_kpi_card(_in(8.80), _in(5.6), _in(4.03), _in(1.2), "4.20 Seconds", "End-to-End Idempotent Runtime")
    slides.append(s5)

    # Slide 6: Database Design
    s6 = _SlideBuilder(6, "SQLite Star Schema Design", "14 normalized tables, 3 analytical views, PRAGMA foreign_keys = ON, 0 FK violations")
    s6.add_table(
        _in(0.5), _in(1.25), _in(6.3), _in(5.5),
        ["Star Schema Table", "Type", "Rows"],
        [
            ["dim_fund_houses", "Dimension", "10"],
            ["dim_funds", "Dimension", "40"],
            ["dim_investors", "Dimension", "5,000"],
            ["dim_date", "Dimension", "1,297"],
            ["dim_months", "Dimension", "48"],
            ["fact_nav_history", "Fact", "46,000"],
            ["fact_investor_transactions", "Fact", "32,778"],
            ["fact_benchmark_indices", "Fact", "8,050"],
            ["fact_portfolio_holdings", "Fact", "322"],
            ["fact_category_inflows", "Fact", "144"],
            ["fact_aum_by_fund_house", "Fact", "90"],
            ["fact_monthly_sip_inflows / folio / perf", "Fact (3)", "109"],
        ],
        col_ratios=[3.2, 1.3, 1.2],
        font_pt=9.5,
        right_cols={2},
    )
    s6.add_bullet_card(
        _in(7.05), _in(1.25), _in(5.78), _in(5.5),
        "SQL & Warehouse Verification",
        [
            "SQLAlchemy create_engine() + DataFrame.to_sql() batch loading.",
            "3 Prebuilt Views: vw_scheme_summary, vw_investor_flow_summary, vw_fund_house_aum_share.",
            "10 / 10 Analytical Queries Verified: Top 5 AUM, Monthly Avg NAV, SIP YoY Growth, State Flows, Low TER (< 1%).",
            "Indexed Joins on amfi_code, date, investor_id & sector.",
            "database_validation_report.md confirms 0 FK check errors.",
        ],
    )
    slides.append(s6)

    # Slide 7: EDA Findings
    s7 = _SlideBuilder(7, "Exploratory Data Analysis Highlights", "SBI Mutual Fund at ₹12.50L Cr AUM; SIPs reached ₹31,002 Cr (+169.2%); Folios +96.98%")
    s7.add_image(_in(0.5), _in(1.25), _in(6.05), _in(3.85), EDA_CHARTS_DIR / "02_aum_growth.png", media_counter)
    s7.add_image(_in(6.78), _in(1.25), _in(6.05), _in(3.85), EDA_CHARTS_DIR / "03_sip_inflows.png", media_counter)
    s7.add_kpi_card(_in(0.5), _in(5.35), _in(3.85), _in(1.35), f"₹{top_amc['aum_lakh_crore']:.2f} Lakh Cr", "SBI MF AUM (Dec 2025, 19.92% Share)")
    s7.add_kpi_card(_in(4.65), _in(5.35), _in(3.85), _in(1.35), f"₹{sip_info['ath_inflow_crore']:,.0f} Cr", f"All-Time Peak Monthly SIP ({sip_info['ath_month']})")
    s7.add_kpi_card(_in(8.80), _in(5.35), _in(4.03), _in(1.35), f"+{fol_info['pct_growth']:.2f}%", f"Folio Growth ({fol_info['start_folios_crore']:.2f} to {fol_info['end_folios_crore']:.2f} Cr)")
    slides.append(s7)

    # Slide 8: Performance Analytics
    s8 = _SlideBuilder(8, "Performance Analytics & Composite Scorecard", "Dual Calendar & 252-Day CAGR, Sharpe (Rf=6.5%), CAPM Jensen Alpha, Benchmark Comparison")
    s8.add_image(_in(0.5), _in(1.25), _in(6.25), _in(4.25), BENCHMARK_COMPARISON_PNG_PATH, media_counter)
    sc_top5 = [
        [
            int(r["Rank"]),
            r["Fund Name"][:29] + ("..." if len(r["Fund Name"]) > 29 else ""),
            f"{r['3Y CAGR']*100:.1f}%",
            f"{r['Sharpe Ratio']:.2f}",
            f"{r['Composite Score']:.1f}",
        ]
        for _, r in top_sc.head(5).iterrows()
    ]
    s8.add_table(
        _in(6.95), _in(1.25), _in(5.88), _in(2.95),
        ["Rk", "Top Scored Fund", "3Y CAGR", "Sharpe", "Score"],
        sc_top5,
        col_ratios=[0.5, 3.0, 1.0, 0.9, 0.9],
        font_pt=9.5,
        right_cols={0, 2, 3, 4},
    )
    liq_ab = ab.loc[ab["Scheme Code"] == 120507].iloc[0]
    s8.add_bullet_card(
        _in(6.95), _in(4.35), _in(5.88), _in(2.45),
        "Formula Audit Verified",
        [
            f"CAPM Jensen Alpha separates excess skill from Rf (Liquid 120507: {liq_ab['CAPM Jensen Alpha (Annualized)']*100:.2f}% vs {liq_ab['Annualized Alpha']*100:.2f}% raw).",
            "5Y CAGR explicitly N/A (history = 4.40 yrs < 5.0 yrs).",
        ],
        size_pt=11.0,
    )
    slides.append(s8)

    # Slide 9: Power BI Dashboard
    s9 = _SlideBuilder(9, "Power BI Dashboard Architecture & Blocker Audit", "Prepared 19 CSV model tables, DAX measure library, M queries & 4-page design blueprint")
    s9.add_textbox(
        _in(0.5), _in(1.22), _in(12.33), _in(0.90),
        [
            _para("TRANSPARENT TOOLING AUDIT: bluestock_mf.pbix Not Auto-Generated Headlessly", size_pt=12.5, color="92400E", bold=True, space_after_pt=2),
            _para(
                "Power BI Desktop 2.161.851.0 is a GUI Store app without CLI/COM automation for .pbix binary compilation. "
                "Instead of fabricating screenshots, all 19 star-schema CSV datasets, DAX measures & M scripts are ready for 1-click Desktop import.",
                size_pt=10.5, color=SLATE_DARK, space_after_pt=0,
            ),
        ],
        fill=AMBER_BG,
        border=AMBER_BORDER,
    )
    s9.add_bullet_card(
        _in(0.5), _in(2.35), _in(6.0), _in(4.45),
        "Prepared 4-Page Design Specification",
        [
            "Page 1 Executive Overview: AMC AUM, Monthly SIPs, Folios, Fund House share.",
            "Page 2 Fund Performance: Normalized NAV, CAGR, Sharpe, CAPM Alpha & Beta.",
            "Page 3 Investor Analytics: Cohorts, Demographics, State SIPs, T30/B30, Continuity.",
            "Page 4 Risk & Advanced: VaR/CVaR, Rolling Sharpe, Sector HHI & Scorecard.",
        ],
    )
    s9.add_bullet_card(
        _in(6.75), _in(2.35), _in(6.08), _in(4.45),
        "Interactive Controls & Engineered Artifacts",
        [
            "Mandatory Slicers (>= 2/page): Date Range, Fund House, Category, Risk Grade, Cohort.",
            "dashboard/prepare_powerbi_data.py -> 19 CSV tables (101,071 rows).",
            "dashboard/dax_measures.dax -> 28 copy-ready DAX KPIs & ratios.",
            "dashboard/power_query_m.pq -> Parameterized pPreparedDataDir ingestion.",
        ],
    )
    slides.append(s9)

    # Slide 10: Investor Analytics
    s10 = _SlideBuilder(10, "Investor Demographics, Cohorts & SIP Continuity", "5,000 investors across 12 states; Cohort 2024 ₹225.81 Cr gross purchases; T30 share 66.72%")
    s10.add_image(_in(0.5), _in(1.25), _in(5.9), _in(3.65), EDA_CHARTS_DIR / "06b_t30_b30_distribution.png", media_counter)
    coh_rows = [
        [
            int(r["Cohort Year"]),
            f"{int(r['Unique Investors']):,}",
            f"₹{r['Average SIP Amount (INR)']:,.0f}",
            f"₹{r['Total Invested (INR Crore)']:.2f} Cr",
        ]
        for _, r in coh.iterrows()
    ]
    s10.add_table(
        _in(6.65), _in(1.25), _in(6.18), _in(1.85),
        ["Cohort Year", "Investors", "Avg SIP Amount", "Gross Purchases*"],
        coh_rows,
        col_ratios=[1.2, 1.2, 1.8, 1.9],
        font_pt=10.5,
        right_cols={0, 1, 2, 3},
    )
    s10.add_bullet_card(
        _in(6.65), _in(3.30), _in(6.18), _in(3.5),
        "SIP Continuity & Demographic Takeaways",
        [
            "*Gross purchases exclude Redemptions (₹123.31 Cr in 2024; ₹1.15 Cr in 2025).",
            f"Eligible >= 6 SIPs: {cont['eligible_investors']:,} / {cont['total_sip_investors']:,} SIP investors.",
            f"Regular (<= 35d): {cont['regular_investors']} ({cont['continuity_rate_pct']:.2f}%) | At-Risk: {cont['at_risk_investors']:,} ({cont['at_risk_pct']:.2f}%).",
            "Demographics: Ages 26–35 lead (40.66%), 66.74% Male / 33.26% Female.",
        ],
        size_pt=11.5,
    )
    s10.add_kpi_card(_in(0.5), _in(5.15), _in(2.85), _in(1.65), "66.72%", "T30 City-Tier Share of SIP Volume")
    s10.add_kpi_card(_in(3.55), _in(5.15), _in(2.85), _in(1.65), f"{cont['mean_avg_gap_days']:.1f} Days", "Mean Eligible Inter-SIP Gap")
    slides.append(s10)

    # Slide 11: Advanced Risk Analytics
    s11 = _SlideBuilder(11, "Advanced Risk: Historical VaR/CVaR, Rolling Sharpe & HHI", "Evaluating tail downside losses, dynamic Sharpe stability, and equity sector concentration")
    s11.add_image(_in(0.5), _in(1.25), _in(6.6), _in(3.75), ROLLING_SHARPE_CHART_PATH, media_counter)
    s11.add_bullet_card(
        _in(7.30), _in(1.25), _in(5.53), _in(3.75),
        "Tail Risk & Rolling Sharpe Summary",
        [
            f"Highest CVaR (95%): ABSL Small Cap Fund (101207) at {top_var.iloc[0]['CVaR 95% (Positive Loss)']*100:.2f}%/day.",
            f"Lowest CVaR (95%): ICICI Pru Liquid Fund (120507) at {top_var.iloc[-1]['CVaR 95% (Positive Loss)']*100:.2f}%/day.",
            "Liquid 120507 mean 90d Rolling Sharpe: 13.56 (near-zero std, Rf=0).",
        ],
        size_pt=11.5,
    )
    hhi_rows = [
        [r["Scheme Name"], int(r["Number of Sectors"]), f"{r['HHI']:.4f}", r["Concentration Classification"]]
        for _, r in hhi.head(3).iterrows()
    ] + [
        [r["Scheme Name"], int(r["Number of Sectors"]), f"{r['HHI']:.4f}", r["Concentration Classification"]]
        for _, r in hhi.tail(2).iterrows()
    ]
    s11.add_table(
        _in(0.5), _in(5.15), _in(12.33), _in(1.75),
        ["Sector HHI Extremes (34 Equity Funds)", "Sectors", "Normalized HHI", "Concentration Label"],
        hhi_rows,
        col_ratios=[5.0, 0.9, 1.4, 2.3],
        font_pt=9.5,
        right_cols={1, 2},
    )
    slides.append(s11)

    # Slide 12: Fund Recommender
    s12 = _SlideBuilder(12, "Risk-Based Mutual Fund Recommender", "Rule-based matching (src/analytics/recommender.py) strictly within exact risk_grade tiers")
    rec_rows = []
    for prof in ("Low", "Moderate", "High"):
        df_r = m["recs"][prof]
        for _, r in df_r.iterrows():
            rec_rows.append(
                [
                    prof,
                    int(r["Rank"]),
                    int(r["AMFI code"]),
                    r["Scheme name"],
                    r["Risk grade"],
                    f"{r['Sharpe ratio']:.4f}",
                    f"{r['3-year CAGR']*100:.2f}%",
                    f"{abs(r['Historical CVaR (95%)'])*100:.2f}%",
                ]
            )
    s12.add_table(
        _in(0.5), _in(1.25), _in(12.33), _in(4.35),
        ["Appetite", "Rk", "AMFI", "Recommended Mutual Fund Scheme", "Risk Grade", "Sharpe", "3Y CAGR", "CVaR Loss"],
        rec_rows,
        col_ratios=[1.1, 0.5, 0.9, 4.3, 1.2, 1.0, 1.0, 1.1],
        font_pt=10.0,
        right_cols={1, 2, 5, 6, 7},
    )
    s12.add_textbox(
        _in(0.5), _in(5.80), _in(12.33), _in(0.95),
        [
            _para("Governance & Risk Boundaries:", size_pt=11.5, color=NAVY, bold=True, space_after_pt=2),
            _para(
                "Recommender maps Low/Moderate/High 1:1 to exact dataset risk_grade labels (isolating Moderately High [4 funds] and Very High [6 funds]). Educational rule-based ranking only.",
                size_pt=10.5, color=SLATE_DARK, space_after_pt=0,
            ),
        ],
        fill=BG_LIGHT,
        border=TEAL,
    )
    slides.append(s12)

    # Slide 13: Key Business Insights
    s13 = _SlideBuilder(13, "Key Business Insights & Strategic Value", "Actionable findings across asset growth, investor behavior, and risk-adjusted fund selection")
    s13.add_bullet_card(
        _in(0.5), _in(1.25), _in(6.0), _in(5.5),
        "Industry & AMC Takeaways",
        [
            "AMC Scale Concentration: SBI MF holds 19.92% of tracked AUM (₹12.50L Cr), nearly 2x larger than mid-tier AMCs.",
            "Retail SIP Structural Boom: Monthly SIP flows grew +169.2% (2022–2025) to ₹31,002 Cr as folios reached 26.12 Cr.",
            "Core Equity Sector Pillars: Banking (19.31%), IT, and Pharma drive 43.48% of AUM-weighted equity fund holdings.",
        ],
    )
    s13.add_bullet_card(
        _in(6.75), _in(1.25), _in(6.08), _in(5.5),
        "Portfolio & Investor Retention Takeaways",
        [
            "Quality Alpha Over Raw Volatility: Top Scorecard winners delivered ~30%–35% 3Y CAGR with half the tail risk of Small Caps.",
            "Higher Ticket Velocity in Cohort 2025: Average SIP increased +22.8% (₹13,505 vs ₹10,997) among newer 2025 investors.",
            "Preventing Redemptions: High At-Risk SIP gaps highlight need for automated standing-order nudges.",
        ],
    )
    slides.append(s13)

    # Slide 14: Challenges & Limitations
    s14 = _SlideBuilder(14, "Challenges, Limitations & Audit Controls", "Methodological safeguards implemented to prevent fabricated results or misleading ratios")
    s14.add_bullet_card(
        _in(0.5), _in(1.25), _in(12.33), _in(5.5),
        "Verified Project Constraints & Remediation Actions",
        [
            "4.40-Year NAV Window (2022–2026): Preserved 5Y CAGR explicitly as N/A rather than extrapolating partial history.",
            "Calendar vs. Trading-Day CAGR & CAPM Alpha: Added Trading 252d CAGR and Rf-adjusted CAPM Jensen Alpha alongside baseline Day 3 outputs.",
            "Synthetic Daily NAV Independence & Sparse Tx Dates: Documented near-zero correlation (-0.047 to +0.043) and 64.89d mean SIP gaps transparently.",
            "Live MFAPI AMFI Mismatch Audit: Quarantined 6 discrepant live schemes out of fact_nav_history and isolated nav=0.0 row in data/rejected/.",
            "Git DB Exclusion & Tooling Blockers: Removed bluestock_mf.db from Git tracking (.gitignore updated); documented Power BI PBIX CLI unavailability.",
        ],
    )
    slides.append(s14)

    # Slide 15: Conclusion & Future Scope
    s15 = _SlideBuilder(15, "Conclusion & Future Roadmap", "Audited, test-verified capstone ready for evaluation, automation, and production deployment")
    s15.add_bullet_card(
        _in(0.5), _in(1.25), _in(6.0), _in(5.5),
        "Capstone Completion Summary",
        [
            "D1–D4, D6 & D7 Verified: ETL CLI, SQLite Star Schema, 19 EDA Charts, Performance & Risk Metrics, PDF Report & PPTX Deck.",
            "Automated Testing: Expanded pytest coverage across cleaning, DB constraints, queries, EDA, performance, risk & reporting.",
            "Clean Git Readiness: Zero database binaries tracked, zero hardcoded drive paths, reproducible from project root.",
        ],
    )
    s15.add_bullet_card(
        _in(6.75), _in(1.25), _in(6.08), _in(5.5),
        "Bonus & Production Roadmap (B1–B5)",
        [
            "B1 Scheduled Live NAV ETL: scripts/live_nav_fetch.py with SQLite deduplication & 8 PM cron/Task Scheduler templates.",
            "B2 Streamlit Web App: Interactive portal code for local browser deployment.",
            "B3 Monte Carlo & B4 Markowitz Frontier: 5-year stochastic projections & optimal Min-Var / Max-Sharpe allocations.",
            "B5 HTML Email Digest: Automated weekly executive performance report generator.",
        ],
    )
    slides.append(s15)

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

    return output_path


def main() -> int:
    pptx_path = generate_presentation_pptx()
    print(f"Generated Presentation PPTX: {pptx_path} ({pptx_path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
