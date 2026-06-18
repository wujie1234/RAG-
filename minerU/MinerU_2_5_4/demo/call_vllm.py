# file: call_vllm.py
import base64
import requests
from pathlib import Path
import pypdfium2
from io import BytesIO

# =======================
# 固定参数（按实际修改）
# =======================
VLLM_URL = "http://192.168.110.131:30000/v1/chat/completions"
MODEL_ID = "/root/.cache/modelscope/hub/models/OpenDataLab/MinerU2___5-2509-1___2B"
FILE_PATH = Path("/home/data/nongwa/workspace/data/test.pdf")

SYSTEM_PROMPT = (
    "你是文档信息抽取助手。"
    "请根据图片内容抽取关键信息，严格输出 JSON，不要多余解释。"
)
USER_PROMPT = (
    "请从图像/页面中抽取关键信息，仅以 JSON 返回："
    '{"title": "...", "date": "...", "total_amount": "...", "summary": "..."}'
)

def file_to_image_data_uri(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        pdf = pypdfium2.PdfDocument(str(path))
        page = pdf.get_page(0)
        img = page.render(scale=2).to_pil()
        buf = BytesIO()
        img.save(buf, format="JPEG", quality=90)
        b64 = base64.b64encode(buf.getvalue()).decode()
        return f"data:image/jpeg;base64,{b64}"
    else:
        mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        return f"data:{mime};base64,{b64}"

# 转成 base64 Data URI
img_data_uri = file_to_image_data_uri(FILE_PATH)

payload = {
    "model": MODEL_ID,
    "messages": [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": [
            {"type": "text", "text": USER_PROMPT},
            {"type": "image_url", "image_url": {"url": img_data_uri}}
        ]}
    ],
    # 强制模型返回 JSON
    "response_format": {"type": "json_object"},
    "temperature": 0.1,
    "max_tokens": 2048
}

headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer dummy"
}

resp = requests.post(VLLM_URL, headers=headers, json=payload, timeout=300)
resp.raise_for_status()
print(resp.json())
