#!/usr/bin/env python3
# sjdj-form-kit.py — 上海知产局数据产品知识产权登记·填表/PDF 生成通用套件
# v5 终版经验固化（2026-12-09 三轮返工教训）：官方模板逐字复刻、签名用完整手写原图、
# 日期纯印刷零压盖、内部备注禁上提交件、折行不拆词、生成后自动视觉复检。
#
# 用法：
#   python3 tools/sjdj-form-kit.py --config form-config.json --outdir out/
#   form-config.json 字段见 DEFAULT_CONFIG
import argparse, json, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT = '/usr/share/fonts/truetype/lxgw-wenkai/LXGWWenKai-Light.ttf'
pdfmetrics.registerFont(TTFont('FT', FONT))

DEFAULT_CONFIG = {
    "申请人": "王桂桂",
    "产品名": "示例数据产品名称",
    "日期": "2026年1月1日",
    "签名图": "signature.png",          # 完整手写签名原图（含手写日期，勿用 crop 小图）
    "字段清单": {                        # 申请表线上填写字段（平台表单，不生成 PDF）
        "申请人名称": "", "申请人情况": "自然人（中国公民）",
        "证件号": "", "所属省": "", "市/区": "", "联系地址": "",
        "中介代理": "无", "联系人": "", "电子邮箱": "", "手机": "",
        "数据产品名称": "=产品名", "数据产品类型": "数据加工集合",
        "数据来源": "自行产生", "是否交易流通": "是", "使用状态": "自用",
        "更新周期": "按周", "数据格式": "JSON/JSONL",
        "行业分类": "信息传输、软件和信息技术服务业/软件和信息技术服务业",
        "应用场景": "", "采集内容": "", "处理规则": "", "存储结构": "",
        "已知边界如实声明": "", "DOI锚": ""
    },
    "承诺书条款": [],   # 48968 官方 6 条模板；空=用内置官方版
    "归属声明条款": [], # 官方 4 条模板；空=用内置官方版
    "来源说明段落": [],  # 4 段：来源/加工/合规边界/权利声明
    "outdir": "out"
}

CNS_OFFICIAL = [
 '申请人已阅读并充分理解《上海市数据产品知识产权登记存证暂行办法》的内容，并遵守其规定。',
 '申请人已阅读并充分理解《中华人民共和国保守国家秘密法》《中华人民共和国国家安全法》《中华人民共和国数据安全法》《中华人民共和国个人信息保护法》与国家安全、网络安全、数据安全、个人信息相关的法律法规，以及《中华人民共和国民法典》《中华人民共和国专利法》《中华人民共和国著作权法》《中华人民共和国商标法》《中华人民共和国反不正当竞争法》等与知识产权相关的法律法规，并遵守其规定。',
 '申请人所登记的数据产品，不存在任何涉及国家秘密的内容。',
 '申请人尊重并保护他人个人信息和知识产权，不存在无权（含未经合法授权）收集、存储、使用、加工、传输、提供、公开个人信息和/或知识产权的情形。',
 '申请人同意接受上海市知识产权局对该数据产品登记的审查，如果发现存在违反上述承诺的情形，数据产品将不予登记，已经登记的，将撤销登记。',
 '因违反上述承诺而导致的任何法律问题或纠纷，申请人对此承担全部民事、行政以及刑事责任。',
]
QY_OFFICIAL = [
 '申请人独立完成的数据产品，其数据产品知识产权权益归属于申请人。',
 '申请人委托申请的数据产品，申请人已与受托人约定由申请人享有数据产品知识产权权益。',
 '申请人与他人共同完成的数据产品，申请人已与共同完成人约定由申请人享有数据产品知识产权权益。',
 '对于上述第2条、第3条，如果存在未约定或约定不明的情形，申请人承担相应法律后果。',
]

# —— 硬性纪律（三轮返工教训固化，违反即断言失败不产出）——
def assert_discipline(cfg, sig_path):
    problems = []
    if not os.path.exists(sig_path):
        problems.append('签名图不存在（禁用 crop 小图，用完整手写原图）')
    else:
        im = Image.open(sig_path)
        if im.size[0] < 400:
            problems.append(f'签名图过小 {im.size}——疑为 crop，48968 过审件用 560x180 完整原图')
    for key in ('来源说明段落',):
        joined = ' '.join(cfg.get(key, []))
        for bad in ('授权范式', '线上签章·', '霞鹜文档'):
            if bad in joined:
                problems.append(f'内部备注词「{bad}」出现在来源说明——内部注释禁上提交件')
    if problems:
        for p in problems: print('✗ 纪律断言失败:', p)
        sys.exit(1)

def wrap(c, text, x, y, maxw=470, size=11, leading=19):
    c.setFont('FT', size)
    import re as _re
    for seg in text.split('\n'):
        while seg:
            n = len(seg)
            for i in range(min(n, 60), 0, -1):
                if c.stringWidth(seg[:i], 'FT', size) < maxw:
                    if i < len(seg) and _re.match(r'[A-Za-z0-9]', seg[i-1]) and _re.match(r'[A-Za-z0-9]', seg[i]):
                        sp = seg.rfind(' ', 0, i)
                        if sp > 10: i = sp + 1
                    n = i; break
            c.drawString(x, y, seg[:n]); y -= leading; seg = seg[n:].lstrip()
    return y

def build_sign_pdf(fname, title_lines, intro, clauses, name, prod, sig):
    c = canvas.Canvas(fname, pagesize=(595, 842))
    y = 780; c.setFont('FT', 16)
    for t in title_lines:
        c.drawString((595 - c.stringWidth(t, 'FT', 16)) / 2, y, t); y -= 24
    y -= 14; c.setFont('FT', 12)
    c.drawString(68, y, name); w1 = c.stringWidth(name, 'FT', 12); c.line(68, y-3, 68+w1, y-3)
    x2 = 68+w1+8; c.drawString(x2, y, '作为'); x3 = x2 + c.stringWidth('作为', 'FT', 12) + 8
    c.drawString(x3, y, prod); w3 = c.stringWidth(prod, 'FT', 12); c.line(x3, y-3, x3+w3, y-3)
    y -= 20
    y = wrap(c, '数据产品知识产权登记的申请人，现' + intro, 68, y, 475, 12, 20); y -= 6
    for i, cl in enumerate(clauses, 1):
        y = wrap(c, f'{i}. {cl}', 60, y, 475, 11, 19); y -= 4
    c.setFont('FT', 12); c.drawString(90, 235, '申请人：（签字/盖章）')
    c.drawImage(sig, 255, 222, width=140, height=140*Image.open(sig).size[1]/Image.open(sig).size[0], mask=[254,255,254,255,254,255])
    c.drawString(90, 180, '日  期：' + cfg['日期'])  # 纯印刷，零压盖
    c.save()

def build_source_pdf(fname, paras, name, prod, sig):
    c = canvas.Canvas(fname, pagesize=(595, 842))
    c.setFont('FT', 16); c.drawString(70, 780, '来源合法性说明')
    c.setFont('FT', 12); c.line(70, 770, 525, 770); y = 745
    for p in paras:
        y = wrap(c, p, 70, y, 455, 11.5, 19); y -= 10
    y -= 30
    c.setFont('FT', 12); c.drawString(90, y, '申请人：（签字/盖章）')
    c.drawImage(sig, 255, y-13, width=140, height=140*Image.open(sig).size[1]/Image.open(sig).size[0], mask=[254,255,254,255,254,255])
    c.drawString(90, y-45, '日  期：' + cfg['日期'])
    c.save()

def write_field_list(path, cfg):
    fl = cfg['字段清单']; lines = ['第三件·sjdj 平台申请表线上填写清单', '='*50]
    for k, v in fl.items():
        v = cfg['产品名'] if v == '=产品名' else v
        lines.append(f'{k}：{v}')
    lines += ['', '【附件上传】1. 来源合法性说明 PDF  2. 承诺书 PDF  3. 权益归属声明 PDF（均为本 kit 生成）']
    open(path, 'w', encoding='utf-8').write('\n'.join(lines))

def visual_recheck(outdir, files):
    """复检三步纪律：转图→保存→供逐元素目检（输出清单供人工/上级 agent 核对）"""
    checks = []
    for f in files:
        png = os.path.join(outdir, 'check-' + os.path.basename(f).replace('.pdf', ''))
        subprocess.run(['pdftoppm', '-png', '-r', '110', '-f', '1', '-l', '1', f, png], check=True)
        checks.append(png + '-1.png')
    print('✓ 视觉复检图已生成（逐元素对照清单）：')
    print('  ①标题居中/双行 ②姓名+产品名下划线 ③条款完整 ④签名=完整原图 ⑤日期纯印刷零压盖 ⑥无内部备注 ⑦无正文重叠')

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', required=True)
    ap.add_argument('--outdir', default=None)
    a = ap.parse_args()
    cfg = {**DEFAULT_CONFIG, **json.load(open(a.config, encoding='utf-8'))}
    outdir = a.outdir or cfg['outdir']; os.makedirs(outdir, exist_ok=True)
    sig = os.path.abspath(cfg['签名图'])
    assert_discipline(cfg, sig)
    cns = cfg['承诺书条款'] or CNS_OFFICIAL
    qy = cfg['归属声明条款'] or QY_OFFICIAL
    files = [
        os.path.join(outdir, f"{cfg.get('前缀','')}-承诺书.pdf"),
        os.path.join(outdir, f"{cfg.get('前缀','')}-权益归属声明.pdf"),
    ]
    build_sign_pdf(files[0], ['数据产品不涉及国家秘密、不侵害', '他人个人信息和知识产权承诺书'], '承诺如下：', cns, cfg['申请人'], cfg['产品名'], sig)
    build_sign_pdf(files[1], ['数据产品知识产权权益归属声明'], '就数据产品知识产权权益归属声明如下：', qy, cfg['申请人'], cfg['产品名'], sig)
    if cfg['来源说明段落']:
        f3 = os.path.join(outdir, f"{cfg.get('前缀','')}-来源合法性说明.pdf")
        build_source_pdf(f3, cfg['来源说明段落'], cfg['申请人'], cfg['产品名'], sig)
        files.append(f3)
    write_field_list(os.path.join(outdir, f"{cfg.get('前缀','')}-申请表线上填写清单.txt"), cfg)
    visual_recheck(outdir, files)
    print('✓ 产出:', ', '.join(os.path.basename(f) for f in files))
