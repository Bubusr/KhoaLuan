import re

SLIDES = r"C:\Users\tinal\AppData\Local\Temp\claude\D--CODE-KhoaLuan\94e7caa6-64e7-4d19-a9a8-8f82d27ee3c8\scratchpad\slides.html"

def read_b64(name):
    with open(name, "r", encoding="utf-8") as f:
        return f.read().strip()

offline_b64 = read_b64("pipeline_offline_database_b64.txt")
online_b64 = read_b64("pipeline_online_retrieval_b64.txt")
overview_b64 = read_b64("pipeline_bone_rag_b64.txt")

with open(SLIDES, "r", encoding="utf-8") as f:
    html = f.read()

# --- CSS: add .pipeline-img style near .pipeline-label ---
css_anchor = '  .pipeline-label{\n    font-family:"IBM Plex Mono",monospace;\n    font-size:0.7rem;\n    text-transform:uppercase;\n    letter-spacing:0.1em;\n    color:var(--ink-faint);\n    margin-bottom:0.6rem;\n  }\n'
assert css_anchor in html, "css anchor not found"
css_add = css_anchor + '''
  .pipeline-img{
    display:block;
    max-width:100%;
    height:auto;
    margin:0 auto;
    border:1px solid var(--line);
    background:#fff;
    box-shadow:var(--shadow);
  }
  .pipeline-img.tall{ max-height:64vh; width:auto; }
  .overview-fig{ text-align:center; }
  .overview-fig img{
    max-width:100%;
    max-height:66vh;
    width:auto;
    height:auto;
    border:1px solid var(--line);
    background:#fff;
    box-shadow:var(--shadow);
  }
'''
html = html.replace(css_anchor, css_add, 1)

# --- Insert new overview slide (7b) after slide 7's closing </section>, before slide 8 comment ---
slide7_end_anchor = '''      <div class="compare-card" style="border-left:3px solid var(--accent);">
        <div class="lab">Giai đoạn 2 — Online</div>
        <div class="val" style="font-size:1.3rem;">Truy xuất &amp; sinh câu trả lời</div>
        <div class="sub">Phân tích prompt, truy xuất song song, xếp hạng theo khả năng áp dụng, sinh và kiểm tra câu trả lời tại thời điểm hỏi.</div>
      </div>
    </div>
  </div>
</section>

<!-- 8. STAGE 1 PIPELINE -->'''
assert slide7_end_anchor in html, "slide7 end anchor not found"

new_slide = '''      <div class="compare-card" style="border-left:3px solid var(--accent);">
        <div class="lab">Giai đoạn 2 — Online</div>
        <div class="val" style="font-size:1.3rem;">Truy xuất &amp; sinh câu trả lời</div>
        <div class="sub">Phân tích prompt, truy xuất song song, xếp hạng theo khả năng áp dụng, sinh và kiểm tra câu trả lời tại thời điểm hỏi.</div>
      </div>
    </div>
  </div>
</section>

<!-- 7b. FULL PIPELINE FIGURE -->
<section class="slide" id="s7b">
  <div class="slide-num">08 / 15</div>
  <div class="slide-inner">
    <div class="head">
      <div class="kicker">Sơ đồ kiến trúc</div>
      <h2>Toàn bộ luồng xử lý từ câu hỏi đến câu trả lời đã kiểm tra</h2>
    </div>
    <div class="overview-fig">
      <img src="data:image/png;base64,__OVERVIEW_B64__" alt="Sơ đồ tổng quan hệ thống hỏi đáp bệnh lý xương" />
    </div>
  </div>
</section>

<!-- 8. STAGE 1 PIPELINE -->'''
html = html.replace(slide7_end_anchor, new_slide, 1)

# --- Replace slide 8 pipeline CSS diagram with image ---
slide8_pipeline = '''    <div class="pipeline-wrap">
      <div class="pipeline-label">Quy trình</div>
      <div class="pipeline">
        <div class="pnode"><div class="pt">Nguồn y khoa</div><div class="ps">PMC, WHO, AAOS, RCT, guideline</div></div>
        <div class="parrow">→</div>
        <div class="pnode"><div class="pt">Chuẩn hóa &amp; chia đoạn</div><div class="ps">Giữ cấu trúc mục, thông tin nguồn</div></div>
        <div class="parrow">→</div>
        <div class="pnode"><div class="pt">Gắn nhãn bằng LLM</div><div class="ps">Nhãn bạc, explicit/inferred/unknown</div></div>
        <div class="parrow">→</div>
        <div class="pnode"><div class="pt">Ontology + KG</div><div class="ps">Chuẩn hóa khái niệm, quan hệ có nguồn</div></div>
        <div class="parrow">→</div>
        <div class="pnode"><div class="pt">Huấn luyện mô-đun</div><div class="ps">Parser ngữ cảnh · bộ xếp hạng</div></div>
      </div>
    </div>'''
assert slide8_pipeline in html, "slide8 pipeline block not found"
slide8_img = '''    <div class="pipeline-wrap">
      <div class="pipeline-label">Quy trình</div>
      <img class="pipeline-img" src="data:image/png;base64,__OFFLINE_B64__" alt="Pipeline giai đoạn ngoại tuyến: xây cơ sở tri thức và huấn luyện mô-đun" />
    </div>'''
html = html.replace(slide8_pipeline, slide8_img, 1)

# --- Replace slide 10 pipeline CSS diagram with image ---
slide10_pipeline = '''    <div class="pipeline-wrap">
      <div class="pipeline-label">Quy trình</div>
      <div class="pipeline">
        <div class="pnode"><div class="pt">Prompt + ngữ cảnh</div><div class="ps">q_raw giữ nguyên cho truy xuất ngữ nghĩa</div></div>
        <div class="parrow">→</div>
        <div class="pnode"><div class="pt">Phân tích &amp; chuẩn hóa</div><div class="ps">q_structured theo ontology</div></div>
        <div class="parrow">→</div>
        <div class="pnode"><div class="pt">Truy xuất song song</div><div class="ps">BM25 + Dense ‖ duyệt đồ thị tri thức</div></div>
        <div class="parrow">→</div>
        <div class="pnode"><div class="pt">Xếp hạng áp dụng</div><div class="ps">Score(d, q)</div></div>
        <div class="parrow">→</div>
        <div class="pnode"><div class="pt">Sinh &amp; kiểm tra</div><div class="ps">PASS / REVISE / ABSTAIN</div></div>
      </div>
    </div>'''
assert slide10_pipeline in html, "slide10 pipeline block not found"
slide10_img = '''    <div class="pipeline-wrap">
      <div class="pipeline-label">Quy trình</div>
      <img class="pipeline-img" src="data:image/png;base64,__ONLINE_B64__" alt="Pipeline giai đoạn trực tuyến: truy xuất song song, xếp hạng và sinh câu trả lời" />
    </div>'''
html = html.replace(slide10_pipeline, slide10_img, 1)

# --- Renumber slide-num labels: 08..14 -> 09..15 (since we inserted one slide before old #8) ---
# Do this by replacing each unique "NN / 14" with "MM / 15" in order, skipping the new slide already set.
mapping = {
    "01 / 14": "01 / 15",
    "02 / 14": "02 / 15",
    "03 / 14": "03 / 15",
    "04 / 14": "04 / 15",
    "05 / 14": "05 / 15",
    "06 / 14": "06 / 15",
    "07 / 14": "07 / 15",
    "08 / 14": "09 / 15",
    "09 / 14": "10 / 15",
    "10 / 14": "11 / 15",
    "11 / 14": "12 / 15",
    "12 / 14": "13 / 15",
    "13 / 14": "14 / 15",
    "14 / 14": "15 / 15",
}
for old, new in mapping.items():
    count = html.count(old)
    html = html.replace(old, new)
    print(f"{old} -> {new}: {count} replaced")

# Now inject base64 payloads (kept out of the diff text above to keep this script small)
html = html.replace("__OVERVIEW_B64__", overview_b64, 1)
html = html.replace("__OFFLINE_B64__", offline_b64, 1)
html = html.replace("__ONLINE_B64__", online_b64, 1)

with open(SLIDES, "w", encoding="utf-8") as f:
    f.write(html)

print("Done. New length:", len(html))
