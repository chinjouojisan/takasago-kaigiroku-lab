#!/usr/bin/env python3
"""build_pack.py — 会議録テキストから「AIが読めるデータパック」を作る(自治体共通部分 v0)
入力: --minutes 本会議の会議録txt(ファイル名=開催日ID) / --members members.json / --questions questions.json / --days meeting_days.csv
出力: --out 以下に README_FOR_AI.md, index.md, keyword_index.md, members/Mxxx.md, q/<質問ID>.md
質問の本文は会議録から機械的に切り出す(要約・評価はしない)。"""
import argparse,csv,json,os,re,unicodedata,collections
ap=argparse.ArgumentParser()
ap.add_argument('--minutes',required=True);ap.add_argument('--members',required=True)
ap.add_argument('--questions',required=True);ap.add_argument('--days',required=True)
ap.add_argument('--out',required=True);ap.add_argument('--base',default='https://raw.githubusercontent.com/chinjouojisan/takasago-kaigiroku-lab/main/pack');ap.add_argument('--city',default='高砂市')
a=ap.parse_args()
nf=lambda s:unicodedata.normalize('NFKC',s).replace('﨑','崎')
M=json.load(open(a.members,encoding='utf-8'));Q=json.load(open(a.questions,encoding='utf-8'))
mem={m['id']:m for m in M}
name2id={nf(m['name']).replace(' ',''):m['id'] for m in M}
iso={r['fileName']:r['日付'] for r in csv.DictReader(open(a.days,encoding='utf-8-sig'))}
pat1=re.compile(r'^[\s　]*[（(]\s*\d+番\s*(.+?)(君|さん)\s*登壇\s*[）)]\s*$')
pat2=re.compile(r'^[\s　]*\d+番目、\s*\d+番、\s*(.+?)(議員|君|さん)[。\s]*$')
endpat=re.compile(r'^[\s　]*これで(一般質問|総括質問|代表質問)を?(終わります|終了いたします)')
byfile=collections.defaultdict(list)
for q in Q: byfile[q['minutes_file']].append(q)
blocks={};
for f,qs in byfile.items():
    raw=open(os.path.join(a.minutes,f+'.txt'),encoding='utf-8').read()
    lines=raw.split('\n');tl=nf(raw).split('\n')
    marks=[]
    for i,l in enumerate(tl):
        for p in (pat1,pat2):
            m=p.match(l)
            if m: marks.append((i,name2id.get(m.group(1).replace(' ','').replace('　',''))));break
    dd=[]
    for x in marks:
        if dd and dd[-1][1]==x[1] and x[0]-dd[-1][0]<=6: continue
        dd.append(x)
    marks=dd
    end=len(lines)
    for i,l in enumerate(tl):
        if '散会' in l and i>50: end=i+1
    for q in qs:
        idx=[x for x in qs if x['member']==q['member']].index(q)
        cand=[k for k,(i,mid) in enumerate(marks) if mid==q['member']]
        if idx>=len(cand): print('MISSING',q['id']);continue
        k=cand[idx];s=marks[k][0];e=end
        for j in range(k+1,len(marks)):
            if marks[j][1] is not None: e=marks[j][0];break
        for i in range(s+1,e):  # 質問セクションの終わりで切る
            if endpat.match(tl[i]): e=i+1;break
        blocks[q['id']]=(s,e,'\n'.join(lines[s:e]).strip())
import math
_tok=re.compile(r'[一-龥々]{2,}|[ァ-ヶー]{2,}|[A-Za-z]{3,}')
_tf={i:collections.Counter(_tok.findall(nf(b[2]))) for i,b in blocks.items()}
_cmp=re.compile(r'[一-龥々]+(?:[ぁ-ん]{1,3}[一-龥々]+)+')
_tfc={i:collections.Counter(w for w in _cmp.findall(nf(b[2])) if len(w)<=12) for i,b in blocks.items()}
_df=collections.Counter(w for c in _tf.values() for w in c)
_N=len(_tf);_stop={w for w,d in _df.items() if d>_N*0.35}
def _bad(w): return w in _stop or w.endswith(('君','議員','部長','課長','市長','委員','さん','副市長','局長','次長'))
TERMS={i:[w for _,w in sorted(((c*math.log(_N/_df[w]),w) for w,c in _tf[i].items() if not _bad(w) and c>=3),reverse=True)[:15]] for i in _tf}
out=a.out
for d in ('q','members'): os.makedirs(os.path.join(out,d),exist_ok=True)
TYPE={'一般質問':'一般質問','代表質問':'代表質問(会議録では総括質問)'}
def qtitle(q):
    t=(q.get('title_hint') or '(冒頭の発言なし)').split(' / ')[0]
    return re.sub(r'\s+','',t)[:60]
rows=[]
for q in sorted(Q,key=lambda x:(iso.get(x['minutes_file'],''),x['id'])):
    s,e,t=blocks[q['id']];m=mem[q['member']]
    meta=f"""---
id: {q['id']}
type: {TYPE.get(q['type'],q['type'])}
date: {iso.get(q['minutes_file'],'')}
meeting: {q['session']}
member: {m['name']}({q['member']})
faction_declared: {q.get('declared_faction') or '(名乗りなし)'}
terms: {'、'.join(TERMS[q['id']])}
source: 会議録検索システム {a.city}議会 / 会議録ファイル名 {q['minutes_file']}(本文は機械的に切り出した全文。要約ではない)
---
# {m['name']}議員 {TYPE.get(q['type'],q['type'])} {iso.get(q['minutes_file'],'')}

"""
    open(os.path.join(out,'q',q['id']+'.md'),'w',encoding='utf-8').write(meta+t+'\n')
    rows.append((q,len(t)))
# member pages
byk=collections.defaultdict(list)
for q,n in rows: byk[q['member']].append((q,n))
for mid,m in sorted(mem.items()):
    L=[f"---\nid: {mid}\nname: {m['name']}\nyomi: {m.get('yomi','')}\n---\n# {m['name']}議員({m.get('yomi','')})の一般質問・代表質問一覧\n",
       "各行のIDのファイルが会議録の全文です(q/<ID>.md)。冒頭の発言と頻出語は参考で、内容の要約ではありません。頻出語は本文から機械的に抜いた語です(その質問で目立つ語の候補)。探す語がここになくても、本文には出ている場合があるので、近い語の質問を開いて確かめてください。\n"]
    for q,n in byk[mid]:
        L.append(f"- {iso.get(q['minutes_file'],'')} {q['session']} {TYPE.get(q['type'],q['type'])} [{q['id']}](../q/{q['id']}.md)({n}字) 冒頭:「{qtitle(q)}」 頻出語:{'、'.join(TERMS[q['id']])}")
    open(os.path.join(out,'members',mid+'.md'),'w',encoding='utf-8').write('\n'.join(L)+'\n')
# keyword index
KW=['市民病院','子ども医療費','待機児童','学校給食','給食','防災','浸水','ごみ','消防','公共交通','バス','タクシー','高砂駅','曽根駅','阿弥陀','空き家','脱炭素','デジタル','マイナンバー','自治会','高齢者','介護','障害','不登校','ICT','観光','企業誘致','財政','公共施設','水道','下水道','避難所','防犯カメラ','通学路','スポーツ','文化会館','図書館','西港','産業廃棄物','PCB','少子化','ふるさと納税']
txt={q['id']:nf(blocks[q['id']][2]) for q,_ in rows}
K=['# キーワード索引(各語の出現回数が多い質問。出現回数は質問・答弁を含む本文中の語の数)\n']
for k in KW:
    c=[(txt[i].count(nf(k)),i) for i in txt];c=[x for x in c if x[0]>0];c.sort(reverse=True)
    if not c: continue
    K.append(f"## {k}(出現のある質問 {len(c)} 件)")
    for n,i in c[:12]:
        q=next(x for x in Q if x['id']==i);K.append(f"- {mem[q['member']]['name']} {iso.get(q['minutes_file'],'')} [{i}](q/{i}.md) {n}回")
    K.append('')
open(os.path.join(out,'keyword_index.md'),'w',encoding='utf-8').write('\n'.join(K))
# all_questions: 全質問を1ファイルに(1行1質問)。一括で見渡す用
A=['# 全質問一覧(1行1質問。日付順。語は本文から機械的に抜いた頻出語で、要約ではありません)\n','語や話題で質問を探すときは、まずこの1ファイルを見て、近い語の行のIDから q/<ID>.md の全文を開いてください。\n']
for q,n in rows:
    A.append(f"- {iso.get(q['minutes_file'],'')} {mem[q['member']]['name']} {TYPE.get(q['type'],q['type'])} {q['id']} 語:{'、'.join(TERMS[q['id']])}")
open(os.path.join(out,'all_questions.md'),'w',encoding='utf-8').write('\n'.join(A)+'\n')
# 先頭1文字の語索引: term/<先頭の文字>.md
from urllib.parse import quote
qmap={q['id']:q for q,_ in rows}
inv=collections.defaultdict(list)
for i in _tf:
    for c in (_tf[i],_tfc[i]):
        for w,n in c.items():
            if _bad(w) or n<2: continue
            inv[w].append((n,i))
shards=collections.defaultdict(list)
for w,v in inv.items(): shards[w[0]].append((w,sorted(v,reverse=True)))
os.makedirs(os.path.join(out,'term'),exist_ok=True)
SH=[]
for ch,items in sorted(shards.items()):
    items.sort()
    L=[f"# 語索引「{ch}」で始まる語(本文で2回以上出る語。要約ではなく機械的な一覧)\n",f"書式: 語(出てくる質問数) 議員名 日付 質問ID(回数)。回数の多い順に最大8件。全文は q/<質問ID>.md。\n"]
    for w,v in items:
        e='、'.join(f"{mem[qmap[i]['member']]['name']} {iso.get(qmap[i]['minutes_file'],'')} {i}({n})" for n,i in v[:8])
        L.append(f"- {w}({len(v)}質問): {e}")
    open(os.path.join(out,'term',ch+'.md'),'w',encoding='utf-8').write('\n'.join(L)+'\n')
    SH.append((ch,len(items)))
T=["# 語索引の入口(先頭の1文字ごとのページ)\n",f"ページの場所は {a.base}/term/<語の最初の1文字>.md です(例: 「福祉避難所」なら {a.base}/term/{quote('福')}.md)。\n","語の一部(例:「避難所」)は、その語を含む長い語(例:「福祉避難所」)が別の文字のページにあります。近い語も試してください。\n","本文で2回以上出る語だけを載せています。1回だけの語は載っていません。\n","## ページがある文字(括弧内は語の数)\n","、".join(f"{ch}({n})" for ch,n in SH)]
open(os.path.join(out,'term','index.md'),'w',encoding='utf-8').write('\n'.join(T)+'\n')
print('term shards',len(SH),'terms',len(inv))
# index
I=[f"# {a.city}議会 前任期 一般質問・代表質問データパック(v0)\n","目的: AIが議員の質問の全文を探して読めるようにするための索引です。要約・評価は含みません。\n",
   "## 議員別(五十音順)"]
for mid,m in sorted(mem.items(),key=lambda x:x[1].get('yomi','')):
    I.append(f"- [{m['name']}](members/{mid}.md) 質問 {len(byk[mid])} 件")
I+=["","## 他の索引","- [語索引(語の最初の1文字のページから、その語が出る質問を探す)](term/index.md)","- [全質問一覧(1行1質問・頻出語つき。語で探すならまずここ)](all_questions.md)","- [キーワード索引](keyword_index.md)","- [AI向けの使い方](README_FOR_AI.md)",f"\n質問は全部で {len(rows)} 件(一般質問・代表質問)。"]
open(os.path.join(out,'index.md'),'w',encoding='utf-8').write('\n'.join(I)+'\n')
G=f"""# AI向けの使い方({a.city}議会データパック v0)
あなたはこの資料を読んで、市民の質問に答えます。次の決まりを守ってください。
1. 最初に index.md を読みます。語や話題で探すときは、all_questions.md(全質問が1行ずつ、頻出語つき)を見て、近い質問を選びます。探す語が決まっているときは、term/index.md から、その語の最初の1文字のページ(term/<文字>.md)を開くと、その語が出る質問が分かります(例:「福祉避難所」なら term/福.md)。keyword_index.md(出現回数の多い質問)や、各議員のページ(members/<ID>.md)も使えます。選んだら q/<ID>.md の全文を開いて確かめます。議員名で探すときは members/<ID>.md から入ります。\n   - 全議員のページ(19件)を順に開けば、全質問の頻出語を一覧できます。一つの索引に語がなくても、探すのをやめず、他のページも確かめます。
2. 答えは、読んだ本文にあることだけで作ります。本文にないことは「この資料では確認できません」と答えます。推測や一般知識で補いません。
3. 質問者(議員)の発言と、市側(市長・部長など)の答弁を区別します。答弁を議員の主張として書きません。
4. 引用は本文の一字一句をそのまま使い、必ず質問ID(例 R040929A-01)と日付を添えます。
5. 議員を評価・採点しません。「良い・悪い」と言わず、事実の整理と要約にとどめます。
6. この資料は公式の記録ではありません。会議録検索システム(会議録ファイル名で探せます)の原本で確認するよう、答えの最後に一言添えます。
7. この資料の外(ウェブ検索や、あなたの知識)で答えを補いません。資料で見つけられないときは、見つけられなかったと正直に答えます。\n8. 範囲: {a.city}議会の前任期の一般質問・代表質問のみ。委員会や議案の賛否は含みません。
"""
open(os.path.join(out,'README_FOR_AI.md'),'w',encoding='utf-8').write(G)
print('questions',len(rows),'files',len(os.listdir(os.path.join(out,'q'))))
