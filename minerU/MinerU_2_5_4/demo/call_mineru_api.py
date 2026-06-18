# -*- coding: utf-8 -*-
import os
import re
import json
from pathlib import Path
from typing import Any, List, Tuple, Optional

import requests
from PIL import Image, ImageDraw, ImageFont
import pypdfium2

# =======================
# 固定参数
# =======================
MINERU_API_URL = "http://192.168.110.131:8001/file_parse"
VLLM_SERVER_URL = "http://192.168.110.131:30000"
PDF_PATH = "/home/data/nongwa/workspace/data/test.pdf"
BACKEND = "pipeline"
TIMEOUT = 600
RENDER_SCALE = 1.0  # PDF渲染缩放比例

# =======================
# 工具函数
# =======================
def ensure_dir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p

def safe_json_loads(text: Any):
    """解析JSON字符串,处理异常情况"""
    if not isinstance(text, str):
        return text
    s = text.strip()
    try:
        return json.loads(s)
    except Exception:
        # 尝试截取到最后一个有效的}或]
        last_brace = s.rfind("}")
        last_bracket = s.rfind("]")
        cut = max(last_brace, last_bracket)
        if cut != -1:
            try:
                return json.loads(s[:cut+1])
            except Exception:
                pass
        # 移除控制字符再尝试
        s2 = re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F]", "", s)
        return json.loads(s2)

def to_int_bbox(bbox: List[float]) -> Tuple[int,int,int,int]:
    """规范化bbox为整数坐标"""
    if not bbox or len(bbox) < 4:
        return (0, 0, 0, 0)
    x1, y1, x2, y2 = bbox[:4]
    x1, x2 = (x1, x2) if x1 <= x2 else (x2, x1)
    y1, y2 = (y1, y2) if y1 <= y2 else (y2, y1)
    return (int(round(x1)), int(round(y1)), int(round(x2)), int(round(y2)))

def get_font(size: int = 14):
    """获取字体,优先中文字体"""
    font_paths = [
        # Linux 中文字体
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        # 英文字体兜底
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Helvetica.ttc",  # macOS
    ]
    
    for font_path in font_paths:
        if os.path.exists(font_path):
            try:
                return ImageFont.truetype(font_path, size)
            except:
                continue
    
    # 如果都失败,使用默认字体
    return ImageFont.load_default()

def draw_rect_with_label(draw: ImageDraw.ImageDraw, bbox: Tuple[int,int,int,int], 
                         label: str, color: Tuple[int,int,int] = (0,0,0), 
                         width: int = 3, font_size: int = 14):
    """绘制带标签的矩形框"""
    x1, y1, x2, y2 = bbox
    
    # 绘制矩形
    draw.rectangle([x1, y1, x2, y2], outline=color, width=width)
    
    # 绘制标签背景和文字
    if label:
        font = get_font(font_size)
        
        # 获取文字尺寸
        try:
            # PIL 10.0.0+ 使用 textbbox
            text_bbox = draw.textbbox((0, 0), label, font=font)
            text_width = text_bbox[2] - text_bbox[0]
            text_height = text_bbox[3] - text_bbox[1]
        except AttributeError:
            # 旧版本 PIL 使用 textsize
            text_width, text_height = draw.textsize(label, font=font)
        
        # 标签位置(左上角)
        label_x = x1
        label_y = y1 - text_height - 4  # 在框的上方
        
        # 如果标签超出图片上边界,放在框内部
        if label_y < 0:
            label_y = y1 + 2
        
        # 绘制标签背景
        padding = 2
        bg_bbox = [
            label_x - padding,
            label_y - padding,
            label_x + text_width + padding,
            label_y + text_height + padding
        ]
        draw.rectangle(bg_bbox, fill=color)
        
        # 绘制标签文字(白色)
        draw.text((label_x, label_y), label, fill=(255, 255, 255), font=font)

def draw_rect(draw: ImageDraw.ImageDraw, bbox: Tuple[int,int,int,int], 
              color: Tuple[int,int,int] = (0,0,0), width: int = 3):
    """绘制矩形框(无标签)"""
    x1, y1, x2, y2 = bbox
    draw.rectangle([x1, y1, x2, y2], outline=color, width=width)

def draw_poly_with_label(draw: ImageDraw.ImageDraw, poly: List[float], 
                         label: str, color: Tuple[int,int,int] = (0,0,0), 
                         width: int = 3, font_size: int = 14):
    """绘制带标签的多边形"""
    if not poly or len(poly) < 6:
        return
    
    pts = [(int(round(poly[i])), int(round(poly[i+1]))) for i in range(0, len(poly), 2)]
    
    # 绘制多边形
    draw.line(pts + [pts[0]], fill=color, width=width)
    
    # 在第一个点位置绘制标签
    if label and pts:
        font = get_font(font_size)
        x1, y1 = pts[0]
        
        try:
            text_bbox = draw.textbbox((0, 0), label, font=font)
            text_width = text_bbox[2] - text_bbox[0]
            text_height = text_bbox[3] - text_bbox[1]
        except AttributeError:
            text_width, text_height = draw.textsize(label, font=font)
        
        label_x = x1
        label_y = y1 - text_height - 4
        
        if label_y < 0:
            label_y = y1 + 2
        
        padding = 2
        bg_bbox = [
            label_x - padding,
            label_y - padding,
            label_x + text_width + padding,
            label_y + text_height + padding
        ]
        draw.rectangle(bg_bbox, fill=color)
        draw.text((label_x, label_y), label, fill=(255, 255, 255), font=font)

def draw_poly(draw: ImageDraw.ImageDraw, poly: List[float], 
              color: Tuple[int,int,int] = (0,0,0), width: int = 3):
    """绘制多边形(无标签)"""
    if not poly or len(poly) < 6:
        return
    pts = [(int(round(poly[i])), int(round(poly[i+1]))) for i in range(0, len(poly), 2)]
    draw.line(pts + [pts[0]], fill=color, width=width)

# 颜色配置
COLOR = {
    "title":   (230, 57, 70),   # 红
    "text":    (66, 135, 245),  # 蓝
    "image":   (247, 159, 36),  # 橙
    "table":   (39, 174, 96),   # 绿
    "formula": (155, 89, 182),  # 紫
    "caption": (127, 140, 141), # 灰
    "default": (0, 0, 0),       # 黑
}

# 修正 category_id 映射 (根据官方文档)

# category_id 到类型名称的映射 (MinerU 官方定义)
CATEGORY_NAMES = {
    0: "title",             # 标题
    1: "text",              # 文本
    2: "abandon",           # 页眉/页脚/页码/页面注释 (通常要丢弃)
    3: "image",             # 图片
    4: "image_caption",     # 图片标题
    5: "table",             # 表格
    6: "table_caption",     # 表格标题
    7: "table_footnote",    # 表格脚注
    8: "isolate_formula",   # 独立公式(优先级低于14)
    9: "formula_caption",   # 公式标签
    13: "inline_formula",   # 行内公式
    14: "isolate_formula",  # 独立公式(优先级高)
    15: "ocr_text",         # OCR识别文本
}

def get_category_name(cat_id: int) -> str:
    """根据category_id获取类型名称"""
    return CATEGORY_NAMES.get(cat_id, f"unknown_{cat_id}")

def color_for_category(cat_id: int) -> Tuple[int,int,int]:
    """根据category_id返回颜色"""
    if cat_id == 0:  # title
        return COLOR["title"]
    elif cat_id == 1:  # text
        return COLOR["text"]
    elif cat_id in (3, 4):  # image, image_caption
        return COLOR["image"]
    elif cat_id in (5, 6, 7):  # table, table_caption, table_footnote
        return COLOR["table"]
    elif cat_id in (8, 9, 13, 14):  # formulas
        return COLOR["formula"]
    elif cat_id in (4, 6, 7, 9):  # captions and footnotes
        return COLOR["caption"]
    elif cat_id in (2, 15):  # abandon, ocr_text
        return (200, 200, 200)  # 灰色 - 次要信息
    else:
        return COLOR["default"]

# =======================
# 坐标转换函数
# =======================
def scale_bbox(bbox: List[float], sx: float, sy: float) -> List[float]:
    """缩放bbox坐标"""
    x1, y1, x2, y2 = bbox[:4]
    return [x1*sx, y1*sy, x2*sx, y2*sy]

def scale_poly(poly: List[float], sx: float, sy: float) -> List[float]:
    """缩放多边形坐标"""
    out = []
    for i in range(0, len(poly), 2):
        out.append(poly[i] * sx)
        out.append(poly[i+1] * sy)
    return out

# =======================
# 页面尺寸获取
# =======================
def get_page_size_from_middle_json(page_idx: int, middle_json: Optional[dict]) -> Tuple[Optional[float], Optional[float]]:
    """从middle_json获取页面尺寸"""
    if not middle_json:
        return (None, None)
    
    pdf_info = middle_json.get("pdf_info", [])
    if page_idx >= len(pdf_info):
        return (None, None)
    
    page_info = pdf_info[page_idx]
    
    # 尝试从page_size获取
    page_size = page_info.get("page_size", [])
    if isinstance(page_size, list) and len(page_size) >= 2:
        return (float(page_size[0]), float(page_size[1]))
    
    # 兜底: 从所有block的最大坐标推断
    max_x = max_y = 0.0
    for block in page_info.get("preproc_blocks", []):
        bbox = block.get("bbox", [])
        if len(bbox) >= 4:
            max_x = max(max_x, float(bbox[2]))
            max_y = max(max_y, float(bbox[3]))
    
    if max_x > 0 and max_y > 0:
        return (max_x, max_y)
    
    return (None, None)

def get_page_info_from_model_output(page_idx: int, model_output: Any) -> Tuple[Optional[float], Optional[float], int]:
    """从model_output获取页面信息(宽度,高度,旋转角度)"""
    if not model_output:
        return (None, None, 0)
    
    page_item = None
    if isinstance(model_output, list):
        # 按索引直接获取
        if page_idx < len(model_output) and isinstance(model_output[page_idx], dict):
            page_item = model_output[page_idx]
        else:
            # 按page_no匹配
            for item in model_output:
                if isinstance(item, dict):
                    page_no = item.get("page_info", {}).get("page_no")
                    if page_no in (page_idx, page_idx + 1):  # 兼容0基和1基
                        page_item = item
                        break
    
    if not isinstance(page_item, dict):
        return (None, None, 0)
    
    page_info = page_item.get("page_info", {}) or {}
    width = page_info.get("width")
    height = page_info.get("height")
    rotate = page_info.get("rotate", 0)
    
    try:
        rotate = int(rotate)
    except:
        rotate = 0
    
    return (
        float(width) if width else None,
        float(height) if height else None,
        rotate
    )

# =======================
# 解析和保存结果
# =======================
def parse_and_save_all(file_json: dict, out_dir: Path, key: str):
    """解析并保存所有返回结果"""
    res = file_json["results"][key]
    
    # 保存markdown
    md_content = res.get("md_content", "")
    ensure_dir(out_dir)
    (out_dir / "md_content.md").write_text(md_content, encoding="utf-8")
    
    # 解析并保存JSON结果
    parsed = {}
    for name in ["middle_json", "model_output", "content_list"]:
        raw = res.get(name)
        if raw is None:
            parsed[name] = None
            continue
        
        obj = safe_json_loads(raw)
        parsed[name] = obj
        (out_dir / f"{name}.json").write_text(
            json.dumps(obj, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
    
    return md_content, parsed["middle_json"], parsed["model_output"], parsed["content_list"]

# =======================
# PDF渲染
# =======================
def render_pdf_pages(pdf_path: str, out_dir: Path, scale: float = 1.0) -> List[Path]:
    """渲染PDF每一页为图片"""
    doc = pypdfium2.PdfDocument(pdf_path)
    image_paths: List[Path] = []
    
    for page_index in range(len(doc)):
        page = doc.get_page(page_index)
        pil = page.render(scale=scale).to_pil()
        p = out_dir / f"page_{page_index:04d}.jpg"
        pil.save(p, "JPEG", quality=92)
        image_paths.append(p)
    
    return image_paths

# =======================
# 三种标注方式
# =======================
def overlay_middle_json(base_img_path: Path, page_idx: int, middle_json: dict, out_path: Path):
    """使用middle_json标注"""
    if not middle_json:
        return
    
    pdf_info = middle_json.get("pdf_info", [])
    if page_idx >= len(pdf_info):
        return
    
    page_info = pdf_info[page_idx]
    img = Image.open(base_img_path).convert("RGB")
    W_img, H_img = img.size
    draw = ImageDraw.Draw(img)
    
    # 获取源页面尺寸
    W_src, H_src = get_page_size_from_middle_json(page_idx, middle_json)
    if not W_src or not H_src:
        W_src, H_src = W_img, H_img
    
    # 计算缩放比例
    sx = W_img / W_src if W_src else 1.0
    sy = H_img / H_src if H_src else 1.0
    
    # 绘制所有block
    for block in page_info.get("preproc_blocks", []):
        bbox = block.get("bbox", [])
        if len(bbox) >= 4:
            scaled_bbox = scale_bbox(bbox, sx, sy)
            block_type = block.get("type", "block")
            draw_rect_with_label(
                draw, 
                to_int_bbox(scaled_bbox), 
                block_type,  # 🎯 添加类型标签
                color_for_type(block_type), 
                width=3,
                font_size=12
            )
    
    ensure_dir(out_path.parent)
    img.save(out_path, "JPEG", quality=92)

def overlay_model_output(base_img_path: Path, page_idx: int, model_output: Any, out_path: Path):
    """使用model_output标注 - 官方映射版"""
    if not model_output:
        return
    
    img = Image.open(base_img_path).convert("RGB")
    W_img, H_img = img.size
    draw = ImageDraw.Draw(img)
    
    # 获取页面数据
    page_item = None
    if isinstance(model_output, list):
        if page_idx < len(model_output) and isinstance(model_output[page_idx], dict):
            page_item = model_output[page_idx]
        else:
            for item in model_output:
                if isinstance(item, dict):
                    page_no = item.get("page_info", {}).get("page_no")
                    if page_no in (page_idx, page_idx + 1):
                        page_item = item
                        break
    
    if not isinstance(page_item, dict):
        return
    
    # 获取源页面尺寸
    W_src, H_src, rotate = get_page_info_from_model_output(page_idx, model_output)
    if not W_src or not H_src:
        W_src, H_src = W_img, H_img
    
    # 计算缩放比例
    sx = W_img / W_src if W_src else 1.0
    sy = H_img / H_src if H_src else 1.0
    
    # 🎯 按score排序,低分先画(背景),高分后画(前景)
    layout_dets = page_item.get("layout_dets", [])
    sorted_dets = sorted(layout_dets, key=lambda x: x.get("score", 0))
    
    # 绘制检测框
    for det in sorted_dets:
        cat_id = det.get("category_id")
        poly = det.get("poly")
        bbox = det.get("bbox")
        score = det.get("score", 0)
        
        # 🎯 根据需要可以跳过某些类别
        # category_id=2 (页眉页脚) 通常可以跳过
        # category_id=15 (OCR文本) 根据需要决定是否显示
        SKIP_CATEGORIES = [2]  # 跳过页眉页脚
        if cat_id in SKIP_CATEGORIES:
            continue
        
        # 获取类型名称和颜色
        type_name = get_category_name(cat_id)
        color = color_for_category(cat_id)
        
        # 🎯 添加置信度到标签
        label = f"{type_name} ({score:.2f})"
        
        # 绘制
        if poly:
            scaled_poly = scale_poly(poly, sx, sy)
            draw_poly_with_label(
                draw, 
                scaled_poly, 
                label,
                color, 
                width=3,
                font_size=11
            )
        elif bbox:
            scaled_bbox = scale_bbox(bbox, sx, sy)
            draw_rect_with_label(
                draw, 
                to_int_bbox(scaled_bbox), 
                label,
                color, 
                width=3,
                font_size=11
            )
    
    ensure_dir(out_path.parent)
    img.save(out_path, "JPEG", quality=92)

# 修正 color_for_type 函数以匹配官方定义
def color_for_type(type_name: str) -> Tuple[int, int, int]:
    """根据类型名称返回颜色"""
    type_to_id = {
        "title": 0,              # ✅ 修正: 标题是0
        "text": 1,               # ✅ 修正: 文本是1
        "abandon": 2,            # ✅ 页眉页脚
        "image": 3,
        "image_caption": 4,
        "table": 5,
        "table_caption": 6,
        "table_footnote": 7,
        "isolate_formula": 8,    # 或14
        "formula_caption": 9,
        "inline_formula": 13,
        "ocr_text": 15,
        "unknown": -1
    }
    cat_id = type_to_id.get(type_name, -1)
    return color_for_category(cat_id)
def overlay_content_list(base_img_path: Path, page_idx: int, content_list: Any, 
                         out_path: Path, middle_json: dict = None):
    """使用content_list标注 - 带调试的版本"""
    if not content_list or not isinstance(content_list, list):
        return
    
    img = Image.open(base_img_path).convert("RGB")
    W_img, H_img = img.size
    draw = ImageDraw.Draw(img)
    
    W_pdf, H_pdf = get_page_size_from_middle_json(page_idx, middle_json)
    if not W_pdf or not H_pdf:
        W_pdf, H_pdf = 595, 841
    
    # ========================================
    # 🎯 方案1: 使用固定参数
    # ========================================
    USE_FIXED_PARAMS = False  # 设为True使用固定参数
    
    if USE_FIXED_PARAMS:
        SCALE_X = 1.2
        SCALE_Y = 1.2
        OFFSET_X = 150
        OFFSET_Y = 0
    else:
        # 🎯 方案2: 自动计算参数
        pdf_info = middle_json.get("pdf_info", []) if middle_json else []
        if page_idx < len(pdf_info):
            middle_blocks = pdf_info[page_idx].get("preproc_blocks", [])
            content_items = [item for item in content_list 
                           if isinstance(item, dict) and item.get("page_idx") == page_idx]
            
            if middle_blocks and content_items:
                m_bbox = middle_blocks[0].get("bbox", [])
                c_bbox = content_items[0].get("bbox", [])
                
                if len(m_bbox) >= 4 and len(c_bbox) >= 4:
                    # 自动计算
                    SCALE_X = (c_bbox[2] - c_bbox[0]) / (m_bbox[2] - m_bbox[0])
                    SCALE_Y = (c_bbox[3] - c_bbox[1]) / (m_bbox[3] - m_bbox[1])
                    OFFSET_X = c_bbox[0] - m_bbox[0] * SCALE_X
                    OFFSET_Y = c_bbox[1] - m_bbox[1] * SCALE_Y
                else:
                    SCALE_X = SCALE_Y = 1.0
                    OFFSET_X = OFFSET_Y = 0.0
            else:
                SCALE_X = SCALE_Y = 1.0
                OFFSET_X = OFFSET_Y = 0.0
        else:
            SCALE_X = SCALE_Y = 1.0
            OFFSET_X = OFFSET_Y = 0.0
    
    # ========================================
    # 绘制bbox
    # ========================================
    for item in content_list:
        if not isinstance(item, dict):
            continue
        if item.get("page_idx") != page_idx:
            continue
        
        bbox = item.get("bbox", [])
        if len(bbox) >= 4:
            # 步骤1: 去除偏移
            bbox_no_offset = [
                bbox[0] - OFFSET_X,
                bbox[1] - OFFSET_Y,
                bbox[2] - OFFSET_X,
                bbox[3] - OFFSET_Y
            ]
            
            # 步骤2: 分别用X和Y的缩放因子(支持非等比缩放)
            bbox_in_pdf = [
                bbox_no_offset[0] / SCALE_X,
                bbox_no_offset[1] / SCALE_Y,
                bbox_no_offset[2] / SCALE_X,
                bbox_no_offset[3] / SCALE_Y
            ]
            
            # 步骤3: 缩放到图片坐标系
            sx = W_img / W_pdf
            sy = H_img / H_pdf
            final_bbox = [
                bbox_in_pdf[0] * sx,
                bbox_in_pdf[1] * sy,
                bbox_in_pdf[2] * sx,
                bbox_in_pdf[3] * sy
            ]
            
            # 获取类型
            item_type = item.get("type", "unknown")
            
            # 🔍 调试: 检测异常长宽比
            width = final_bbox[2] - final_bbox[0]
            height = final_bbox[3] - final_bbox[1]
            if width / height > 10 or height / width > 10:
                print(f"⚠️  Abnormal bbox detected on page {page_idx}:")
                print(f"    Type: {item_type}")
                print(f"    Original: {bbox}")
                print(f"    Final: {final_bbox}")
                print(f"    Width/Height = {width/height:.1f}")
            
            draw_rect_with_label(
                draw, 
                to_int_bbox(final_bbox), 
                item_type,  # 🎯 添加类型标签
                color_for_type(item_type), 
                width=3,
                font_size=12
            )
    
    ensure_dir(out_path.parent)
    img.save(out_path, "JPEG", quality=92)

def debug_content_list_coordinates(page_idx: int, middle_json: dict, content_list: list):
    """调试content_list坐标问题"""
    if not middle_json or not content_list:
        return
    
    pdf_info = middle_json.get("pdf_info", [])
    if page_idx >= len(pdf_info):
        return
    
    print(f"\n{'='*60}")
    print(f"Page {page_idx} Coordinate Analysis")
    print(f"{'='*60}")
    
    # 获取PDF原始尺寸
    page_size = pdf_info[page_idx].get("page_size", [595, 841])
    print(f"PDF page size: {page_size}")
    
    # 分析middle_json的坐标范围
    middle_blocks = pdf_info[page_idx].get("preproc_blocks", [])
    if middle_blocks:
        print(f"\n📊 Middle_json blocks ({len(middle_blocks)} total):")
        for i, block in enumerate(middle_blocks[:3]):  # 只显示前3个
            bbox = block.get("bbox", [])
            block_type = block.get("type", "unknown")
            if len(bbox) >= 4:
                width = bbox[2] - bbox[0]
                height = bbox[3] - bbox[1]
                print(f"  [{i}] {block_type:8s}: bbox={bbox}, w={width:.1f}, h={height:.1f}")
    
    # 分析content_list的坐标范围
    content_items = [item for item in content_list 
                     if isinstance(item, dict) and item.get("page_idx") == page_idx]
    
    if content_items:
        print(f"\n📊 Content_list items ({len(content_items)} total):")
        for i, item in enumerate(content_items[:3]):  # 只显示前3个
            bbox = item.get("bbox", [])
            item_type = item.get("type", "unknown")
            if len(bbox) >= 4:
                width = bbox[2] - bbox[0]
                height = bbox[3] - bbox[1]
                print(f"  [{i}] {item_type:8s}: bbox={bbox}, w={width:.1f}, h={height:.1f}")
        
        # 计算坐标转换参数
        if middle_blocks and len(middle_blocks[0].get("bbox", [])) >= 4:
            m_bbox = middle_blocks[0]["bbox"]
            c_bbox = content_items[0]["bbox"]
            
            # 计算缩放比例
            scale_x = (c_bbox[2] - c_bbox[0]) / (m_bbox[2] - m_bbox[0])
            scale_y = (c_bbox[3] - c_bbox[1]) / (m_bbox[3] - m_bbox[1])
            
            # 计算偏移量
            offset_x = c_bbox[0] - m_bbox[0] * scale_x
            offset_y = c_bbox[1] - m_bbox[1] * scale_y
            
            print(f"\n🎯 Calculated parameters:")
            print(f"  SCALE_X  = {scale_x:.3f}")
            print(f"  SCALE_Y  = {scale_y:.3f}")
            print(f"  OFFSET_X = {offset_x:.3f}")
            print(f"  OFFSET_Y = {offset_y:.3f}")
            
            # 检测异常长宽比
            if scale_x / scale_y > 1.5 or scale_y / scale_x > 1.5:
                print(f"  ⚠️  WARNING: Non-uniform scaling detected!")
                print(f"      X/Y ratio = {scale_x/scale_y:.2f}")

# 修改main函数,添加调试调用
def main():
    # 1. 请求MinerU接口
    print(f"Processing PDF: {PDF_PATH}")
    files = [("files", (os.path.basename(PDF_PATH), open(PDF_PATH, "rb"), "application/pdf"))]
    data = {
        "backend": BACKEND,
        "server_url": VLLM_SERVER_URL,
        "parse_method": "auto",
        "lang_list": "ch",
        "return_md": "true",
        "return_middle_json": "true",
        "return_model_output": "true",
        "return_content_list": "true",
        "start_page_id": "0",
        "end_page_id": "99999",
    }
    
    resp = requests.post(MINERU_API_URL, files=files, data=data, timeout=TIMEOUT)
    resp.raise_for_status()
    
    if resp.headers.get("content-type", "").startswith("application/json"):
        file_json = resp.json()
    else:
        file_json = json.loads(resp.text)
    
    # 2. 解析并保存结果
    base_out = Path(__file__).resolve().parent / "output" / Path(PDF_PATH).stem / BACKEND
    md_content, middle_json, model_output, content_list = parse_and_save_all(
        file_json, base_out, key="test"
    )
    
    # 添加坐标调试
    print("\n" + "="*60)
    print("Analyzing content_list coordinates...")
    print("="*60)
    for i in range(min(3, len(middle_json.get("pdf_info", [])))):
        debug_content_list_coordinates(i, middle_json, content_list)
    
    # 3. 渲染PDF页面
    print("\nRendering PDF pages...")
    page_img_dir = ensure_dir(base_out / "pages_raw")
    page_imgs = render_pdf_pages(PDF_PATH, page_img_dir, scale=RENDER_SCALE)
    
    # 4. 创建标注输出目录
    out_middle = ensure_dir(base_out / "overlays" / "middle_json")
    out_model = ensure_dir(base_out / "overlays" / "model_output")
    out_clist = ensure_dir(base_out / "overlays" / "content_list")
    
    # 5. 对每页进行标注
    print("Creating overlay images...")
    for idx, img_path in enumerate(page_imgs):
        overlay_middle_json(img_path, idx, middle_json, out_middle / img_path.name)
        overlay_model_output(img_path, idx, model_output, out_model / img_path.name)
        overlay_content_list(img_path, idx, content_list, out_clist / img_path.name, 
                           middle_json=middle_json)
    
    # 6. 输出结果
    print(f"\n✅ Done! Base directory: {base_out}")
    print(f"  📄 Raw pages:               {page_img_dir}")
    print(f"  🔲 Overlays (middle_json):  {out_middle}")
    print(f"  🔲 Overlays (model_output): {out_model}")
    print(f"  🔲 Overlays (content_list): {out_clist}")

if __name__ == "__main__":
    main()