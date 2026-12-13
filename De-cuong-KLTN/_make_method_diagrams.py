import json, os, math
from PIL import Image, ImageDraw, ImageFont

OUT = r"D:\CODE\KhoaLuan\De-cuong-KLTN\images"
os.makedirs(OUT, exist_ok=True)

FONT_PATH = r"C:\Windows\Fonts\arial.ttf"
FONT_BOLD = r"C:\Windows\Fonts\arialbd.ttf"

def font(size, bold=False):
    p = FONT_BOLD if bold else FONT_PATH
    return ImageFont.truetype(p, size)

STROKE = "#4d5560"
TEXT = "#202124"
BLUE = "#e8f0fe"
GREEN = "#e6f4ea"
YELLOW = "#fef7e0"
PURPLE = "#f3e8fd"
GRAY = "#f1f3f4"
RED = "#fce8e6"
WHITE = "#ffffff"

# --- Excalidraw helpers ---
def rect_el(i,x,y,w,h,fill,seed):
    return {"id":i,"type":"rectangle","x":x,"y":y,"width":w,"height":h,"angle":0,"strokeColor":STROKE,"backgroundColor":fill,"fillStyle":"solid","strokeWidth":2,"strokeStyle":"solid","roughness":1,"opacity":100,"groupIds":[],"frameId":None,"index":None,"roundness":{"type":3},"seed":seed,"version":1,"versionNonce":seed*17+3,"isDeleted":False,"boundElements":[],"updated":1787162291462,"link":None,"locked":False}

def text_el(i,x,y,w,h,text,size,seed,bold=False,align="center"):
    return {"id":i,"type":"text","x":x,"y":y,"width":w,"height":h,"angle":0,"strokeColor":TEXT,"backgroundColor":"transparent","fillStyle":"solid","strokeWidth":1,"strokeStyle":"solid","roughness":0,"opacity":100,"groupIds":[],"frameId":None,"index":None,"roundness":None,"seed":seed,"version":1,"versionNonce":seed*19+7,"isDeleted":False,"boundElements":[],"updated":1787162291462,"link":None,"locked":False,"fontSize":size,"fontFamily":2,"text":text,"textAlign":align,"verticalAlign":"middle","containerId":None,"originalText":text,"autoResize":False,"lineHeight":1.25}

def arrow_el(i,x1,y1,x2,y2,seed):
    return {"id":i,"type":"arrow","x":x1,"y":y1,"width":x2-x1,"height":y2-y1,"angle":0,"strokeColor":STROKE,"backgroundColor":"transparent","fillStyle":"solid","strokeWidth":2,"strokeStyle":"solid","roughness":1,"opacity":100,"groupIds":[],"frameId":None,"index":None,"roundness":None,"seed":seed,"version":1,"versionNonce":seed*23+11,"isDeleted":False,"boundElements":[],"updated":1787162291462,"link":None,"locked":False,"points":[[0,0],[x2-x1,y2-y1]],"startBinding":None,"endBinding":None,"startArrowhead":None,"endArrowhead":"arrow","lastCommittedPoint":None,"elbowed":False}

def save_excalidraw(path,elements):
    doc={"type":"excalidraw","version":2,"source":"https://excalidraw.com","elements":elements,"appState":{"gridSize":None,"viewBackgroundColor":"#ffffff"},"files":{}}
    with open(path,"w",encoding="utf-8") as f: json.dump(doc,f,ensure_ascii=False,indent=2)

# --- PNG drawing helpers ---
def rounded_box(draw, box, fill, text, fs=28, bold=False, radius=18):
    x,y,w,h=box
    draw.rounded_rectangle((x,y,x+w,y+h), radius=radius, fill=fill, outline=STROKE, width=3)
    f=font(fs,bold)
    lines=text.split("\n")
    line_h=int(fs*1.28)
    total=line_h*len(lines)
    yy=y+(h-total)/2
    for line in lines:
        bb=draw.textbbox((0,0), line, font=f)
        tw=bb[2]-bb[0]
        draw.text((x+(w-tw)/2,yy),line,font=f,fill=TEXT)
        yy+=line_h

def arrow(draw, p1, p2, width=4):
    x1,y1=p1; x2,y2=p2
    draw.line((x1,y1,x2,y2),fill=STROKE,width=width)
    ang=math.atan2(y2-y1,x2-x1)
    L=16
    a1=ang+math.radians(150); a2=ang-math.radians(150)
    pts=[(x2,y2),(x2+L*math.cos(a1),y2+L*math.sin(a1)),(x2+L*math.cos(a2),y2+L*math.sin(a2))]
    draw.polygon(pts,fill=STROKE)

def render_offline():
    W,H=1700,1580
    im=Image.new("RGB",(W,H),WHITE); d=ImageDraw.Draw(im)
    src=(500,35,700,100)
    prep=(500,190,700,100)
    annotate=(150,360,600,115)
    onto=(950,360,600,115)
    normalize=(500,550,700,105)
    corpus=(100,745,450,105)
    parser_data=(625,745,450,105)
    rerank_data=(1150,745,450,105)
    kg=(100,930,450,105)
    train_parser=(625,930,450,105)
    train_rerank=(1150,930,450,105)
    db=(100,1115,450,100)
    parser_out=(625,1115,450,100)
    rerank_out=(1150,1115,450,100)
    final=(400,1320,900,115)

    rounded_box(d,src,BLUE,"Nguồn tri thức y khoa",34,True)
    rounded_box(d,prep,GRAY,"Tiền xử lý tài liệu",34,True)
    rounded_box(d,annotate,YELLOW,"Gắn nhãn bạc bằng LLM",32,True)
    rounded_box(d,onto,PURPLE,"Ontology bệnh lý xương",32,True)
    rounded_box(d,normalize,GREEN,"Chuẩn hóa theo ontology",32,True)
    rounded_box(d,corpus,BLUE,"Kho văn bản",32,True)
    rounded_box(d,parser_data,YELLOW,"Dữ liệu train Parser",31,True)
    rounded_box(d,rerank_data,YELLOW,"Dữ liệu train Reranker",31,True)
    rounded_box(d,kg,PURPLE,"Đồ thị tri thức",32,True)
    rounded_box(d,train_parser,GREEN,"Huấn luyện Parser",32,True)
    rounded_box(d,train_rerank,GREEN,"Huấn luyện Reranker",32,True)
    rounded_box(d,db,BLUE,"CSDL tri thức + KG",31,True)
    rounded_box(d,parser_out,PURPLE,"Parser đã train",32,True)
    rounded_box(d,rerank_out,PURPLE,"Reranker đã train",32,True)
    rounded_box(d,final,GREEN,"Tài nguyên offline sẵn sàng",34,True)

    arrow(d,(850,135),(850,190))
    arrow(d,(850,290),(450,360)); arrow(d,(850,290),(1250,360))
    arrow(d,(450,475),(650,550)); arrow(d,(1250,475),(1050,550))
    arrow(d,(850,655),(325,745)); arrow(d,(850,655),(850,745)); arrow(d,(850,655),(1375,745))
    arrow(d,(325,850),(325,930)); arrow(d,(850,850),(850,930)); arrow(d,(1375,850),(1375,930))
    arrow(d,(325,1035),(325,1115)); arrow(d,(850,1035),(850,1115)); arrow(d,(1375,1035),(1375,1115))
    arrow(d,(325,1215),(625,1320)); arrow(d,(850,1215),(850,1320)); arrow(d,(1375,1215),(1075,1320))
    path=os.path.join(OUT,"pipeline_offline_database.png"); im.save(path,quality=96)
    # excalidraw elements mirror
    els=[]; seed=100
    for name,box,fill,txt,fs in [
        ("src",src,BLUE,"Nguồn tri thức y khoa",34),
        ("prep",prep,GRAY,"Tiền xử lý tài liệu",34),
        ("annotate",annotate,YELLOW,"Gắn nhãn bạc bằng LLM",32),
        ("onto",onto,PURPLE,"Ontology bệnh lý xương",32),
        ("normalize",normalize,GREEN,"Chuẩn hóa theo ontology",32),
        ("corpus",corpus,BLUE,"Kho văn bản",32),
        ("parser_data",parser_data,YELLOW,"Dữ liệu train Parser",31),
        ("rerank_data",rerank_data,YELLOW,"Dữ liệu train Reranker",31),
        ("kg",kg,PURPLE,"Đồ thị tri thức",32),
        ("train_parser",train_parser,GREEN,"Huấn luyện Parser",32),
        ("train_rerank",train_rerank,GREEN,"Huấn luyện Reranker",32),
        ("db",db,BLUE,"CSDL tri thức + KG",31),
        ("parser_out",parser_out,PURPLE,"Parser đã train",32),
        ("rerank_out",rerank_out,PURPLE,"Reranker đã train",32),
        ("final",final,GREEN,"Tài nguyên offline sẵn sàng",34)]:
        x,y,w,h=box; els += [rect_el(name+"r",x,y,w,h,fill,seed), text_el(name+"t",x+16,y+12,w-32,h-24,txt,fs,seed+1,bold=True)]; seed+=3
    for j,(p1,p2) in enumerate([((850,135),(850,190)),((850,290),(450,360)),((850,290),(1250,360)),((450,475),(650,550)),((1250,475),(1050,550)),((850,655),(325,745)),((850,655),(850,745)),((850,655),(1375,745)),((325,850),(325,930)),((850,850),(850,930)),((1375,850),(1375,930)),((325,1035),(325,1115)),((850,1035),(850,1115)),((1375,1035),(1375,1115)),((325,1215),(625,1320)),((850,1215),(850,1320)),((1375,1215),(1075,1320))]):
        els.append(arrow_el("a"+str(j),p1[0],p1[1],p2[0],p2[1],seed+j))
    save_excalidraw(os.path.join(OUT,"pipeline_offline_database.excalidraw"),els)


def render_online():
    W,H=1700,1780
    im=Image.new("RGB",(W,H),WHITE); d=ImageDraw.Draw(im)
    q=(135,40,560,90); c=(1005,40,560,90)
    parser=(520,200,660,105); structured=(520,365,660,90)
    sem=(120,535,590,100); graph=(990,535,590,100)
    tc=(120,700,590,90); gc=(990,700,590,90)
    fusion=(540,855,620,90); rerank=(440,1015,820,100)
    evidence=(540,1175,620,90)
    gen=(540,1330,620,90); verify=(540,1485,620,90); out=(540,1640,620,90)
    rounded_box(d,q,BLUE,"Prompt người dùng",32,True)
    rounded_box(d,c,YELLOW,"Clinical context",32,True)
    rounded_box(d,parser,GREEN,"Parser lâm sàng đã train\ntrích xuất + chuẩn hóa",30,True)
    rounded_box(d,structured,PURPLE,"Ngữ cảnh đã chuẩn hóa",31,True)
    rounded_box(d,sem,BLUE,"Truy xuất văn bản",31,True)
    rounded_box(d,graph,PURPLE,"Truy xuất KG",31,True)
    rounded_box(d,tc,BLUE,"Ứng viên văn bản",29,True)
    rounded_box(d,gc,PURPLE,"Ứng viên KG",30,True)
    rounded_box(d,fusion,GRAY,"Hợp nhất ứng viên",31,True)
    rounded_box(d,rerank,GREEN,"Reranker lâm sàng đã train",30,True)
    rounded_box(d,evidence,YELLOW,"Top-k bằng chứng",30,True)
    rounded_box(d,gen,BLUE,"LLM sinh trả lời",29,True)
    rounded_box(d,verify,PURPLE,"Kiểm tra câu trả lời",29,True)
    rounded_box(d,out,GREEN,"PASS / REVISE / ABSTAIN",27,True)
    # arrows
    arrow(d,(415,130),(720,200)); arrow(d,(1285,130),(980,200)); arrow(d,(850,305),(850,365))
    arrow(d,(1180,410),(1285,535))
    # Câu hỏi gốc đi thẳng xuống nhánh truy xuất văn bản.
    arrow(d,(415,130),(415,535))
    arrow(d,(415,635),(415,700)); arrow(d,(1285,635),(1285,700))
    arrow(d,(415,790),(700,855)); arrow(d,(1285,790),(1000,855))
    arrow(d,(850,945),(850,1015)); arrow(d,(850,1115),(850,1175))
    arrow(d,(850,1265),(850,1330)); arrow(d,(850,1420),(850,1485)); arrow(d,(850,1575),(850,1640))
    path=os.path.join(OUT,"pipeline_online_retrieval.png"); im.save(path,quality=96)
    els=[]; seed=500
    for name,box,fill,txt,fs in [
        ("q",q,BLUE,"Prompt người dùng",32),("c",c,YELLOW,"Clinical context",32),
        ("parser",parser,GREEN,"Parser lâm sàng đã train\ntrích xuất + chuẩn hóa",30),("structured",structured,PURPLE,"Ngữ cảnh đã chuẩn hóa",31),
        ("sem",sem,BLUE,"Truy xuất văn bản",31),("graph",graph,PURPLE,"Truy xuất KG",31),
        ("tc",tc,BLUE,"Ứng viên văn bản",29),("gc",gc,PURPLE,"Ứng viên KG",30),("fusion",fusion,GRAY,"Hợp nhất ứng viên",31),
        ("rerank",rerank,GREEN,"Reranker lâm sàng đã train",30),
        ("evidence",evidence,YELLOW,"Top-k bằng chứng",30),("gen",gen,BLUE,"LLM sinh trả lời",29),
        ("verify",verify,PURPLE,"Kiểm tra câu trả lời",29),("out",out,GREEN,"PASS / REVISE / ABSTAIN",27)]:
        x,y,w,h=box; els += [rect_el(name+"r",x,y,w,h,fill,seed), text_el(name+"t",x+16,y+12,w-32,h-24,txt,fs,seed+1,bold=True)]; seed+=3
    arrows=[((415,130),(720,200)),((1285,130),(980,200)),((850,305),(850,365)),((1180,410),(1285,535)),((415,130),(415,535)),((415,635),(415,700)),((1285,635),(1285,700)),((415,790),(700,855)),((1285,790),(1000,855)),((850,945),(850,1015)),((850,1115),(850,1175)),((850,1265),(850,1330)),((850,1420),(850,1485)),((850,1575),(850,1640))]
    for j,(p1,p2) in enumerate(arrows): els.append(arrow_el("a"+str(j),p1[0],p1[1],p2[0],p2[1],seed+j))
    save_excalidraw(os.path.join(OUT,"pipeline_online_retrieval.excalidraw"),els)

if __name__ == "__main__":
    render_offline(); render_online(); print("generated")
