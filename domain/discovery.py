"""Search released notes using bounded typo correction and varied teaching themes."""
from dataclasses import dataclass
from itertools import groupby

from domain import input as parse, notebooks, specimens
from runtime.errors import BusinessError


@dataclass(frozen=True)
class Query:
    text:str
    words:tuple
    contact:bool
    topic:str|None
    limit:int

    @classmethod
    def read(cls,body):
        text=parse.text(body["query"],"search phrase",110)
        words=parse.terms(text)
        if not 1<=len(words)<=14:
            raise BusinessError("Use one to fourteen search terms",400)
        topic=body.get("theme")
        if topic is not None:
            topic=parse.code(topic,"teaching theme")
        return cls(text,words,parse.flag(body.get("contact",False)),topic,
                   parse.whole(body.get("limit",5),"search results",1,25))


def distance(left,right):
    previous=list(range(len(right)+1))
    older=None
    for row,x in enumerate(left,1):
        current=[row]
        for column,y in enumerate(right,1):
            change=int(x!=y)
            value=min(previous[column]+1,current[-1]+1,previous[column-1]+change)
            if older is not None and column>1 and x==right[column-2] and y==left[row-2]:
                value=min(value,older[column-2]+1)
            current.append(value)
        older,previous=previous,current
    return previous[-1]


def similarity(word,token):
    if word==token:
        return 1
    if min(len(word),len(token))<4 or abs(len(word)-len(token))>2:
        return 0
    errors=distance(word,token)
    if errors==1:
        return .57
    return .24 if errors==2 and min(len(word),len(token))>=7 else 0


def phrases(conn,edition):
    rows=conn.execute(
        "SELECT x.entry,x.specimen_revision,n.specimen,n.notebook,n.version,n.theme,n.title,n.excerpt,n.source_line,"
        "n.minutes,n.status,w.token,w.weight FROM edition_entries x JOIN notebook_entries n ON n.id=x.entry "
        "JOIN edition_terms w ON w.edition=x.edition AND w.entry=x.entry WHERE x.edition=? ORDER BY x.entry,w.token",
        (edition,),
    )
    for _key,chunk in groupby(rows,lambda item:item["entry"]):
        entries=list(chunk)
        yield entries[0],[(row["token"],row["weight"]) for row in entries]


def score(words,token_weights):
    contributions=[max((similarity(word,term)*weight for term,weight in token_weights),default=0)
                   for word in words]
    raw=sum(contributions)
    return raw/(len(words)+.1) + .25*sum(x>0 for x in contributions)


def rank(conn,edition,query):
    selected=[]
    exact=conn.execute("SELECT serial FROM specimens WHERE serial=?",(query.text.upper(),)).fetchone()
    for row,tokens in phrases(conn,edition):
        physical=specimens.get(conn,row["specimen"])
        if physical["revision"]!=row["specimen_revision"] or not specimens.allows(physical,query.contact):
            continue
        if not notebooks.indexable(conn,dict(row,id=row["entry"])) or (query.topic and row["theme"]!=query.topic):
            continue
        if exact and exact["serial"]!=row["specimen"]:
            continue
        fit=25.0 if exact else score(query.words,tokens)
        if fit:
            selected.append({"entry":row["entry"],"serial":row["specimen"],"title":row["title"],
                             "theme":row["theme"],"notebook":row["notebook"],"version":row["version"],
                             "excerpt":row["excerpt"],"line":row["source_line"],"minutes":row["minutes"],
                             "label":physical["label"],"condition":physical["condition"],
                             "revision":physical["revision"],"relevance":round(fit,7)})
    selected.sort(key=lambda row:(-row["relevance"],row["serial"],row["notebook"]))
    diverse=[]
    seen_themes=set()
    for item in selected:
        if item["theme"] not in seen_themes:
            diverse.append(item)
            seen_themes.add(item["theme"])
    chosen={item["entry"] for item in diverse}
    diverse.extend(item for item in selected if item["entry"] not in chosen)
    return diverse[:query.limit]


def current(conn):
    item=conn.execute("SELECT * FROM editions WHERE state='active'").fetchone()
    if item is None:
        raise BusinessError("No approved search edition is online",503)
    return item


def search(conn,body,_role):
    query=Query.read(body)
    active=current(conn)
    matches=rank(conn,active["code"],query)
    key=conn.execute(
        "INSERT INTO searches(edition,query,contact,focus,limit_rows) VALUES(?,?,?,?,?)",
        (active["code"],query.text,query.contact,query.topic,query.limit),
    ).lastrowid
    conn.executemany("INSERT INTO search_hits VALUES(?,?,?,?,?)",
                     [(key,r["entry"],i,r["relevance"],r["revision"]) for i,r in enumerate(matches,1)])
    return {"search":key,"edition":active["code"],"generation":active["generation"],"matches":matches}


def receipt(conn,body,_role):
    key=parse.whole(body["search"],"discovery receipt",1,10**9)
    original=parse.one(conn.execute("SELECT * FROM searches WHERE id=?",(key,)),"discovery receipt")
    active=current(conn)
    query=Query.read({"query":original["query"],"contact":bool(original["contact"]),
                      "theme":original["focus"],"limit":original["limit_rows"]})
    live={item["entry"] for item in rank(conn,active["code"],query)} if original["edition"]==active["code"] else set()
    entries=conn.execute("SELECT entry,rank,score FROM search_hits WHERE search=? ORDER BY rank",(key,)).fetchall()
    return {"search":key,"edition":original["edition"],"requires_refresh":original["edition"]!=active["code"],
            "recorded":[{"entry":row["entry"],"rank":row["rank"],"score":row["score"],
                         "available":row["entry"] in live} for row in entries]}
