# Chunk the SQL Server guides: heading-aware, ~300-word cap, ~50-word overlap
import re, sys, glob, os

DOCS_DIR = sys.argv[1] if len(sys.argv) > 1 else "docs"   # folder with the 3 .md guides
MAX_WORDS = 300      # about 400 tokens
OVERLAP_WORDS = 50   # about 15 percent

# Words that the [!INCLUDE] marks stand for in the published page
INCLUDE_WORDS = {
    "ssde-md": "Database Engine",
    "ssdenoversion-md": "SQL Server Database Engine",
    "ssnoversion-md": "SQL Server",
    "tsql-md": "Transact-SQL",
    "ssazure-sqldb": "Azure SQL Database",
    "ssazuremi-md": "Azure SQL Managed Instance",
    "fabric-sqldb": "SQL database in Microsoft Fabric",
    "ssmanstudiofull-md": "SQL Server Management Studio",
    "ssresult-md": "Results",
    "msconame-md": "Microsoft",
    "sssql19-md": "SQL Server 2019",
    "sssql16-md": "SQL Server 2016",
    "sssql14-md": "SQL Server 2014",
    "sssql11-md": "SQL Server 2012",
    "sql2008-md": "SQL Server 2008",
    "ssversion2005-md": "SQL Server 2005",
}

def clean(text):
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)          # frontmatter
    def inc(m):
        name = os.path.basename(m.group(1)).replace(".md", "")
        return INCLUDE_WORDS.get(name, "")                               # unknown ones are dropped
    text = re.sub(r"\[!INCLUDE \[[^\]]*\]\(([^)]*)\)\]", inc, text)
    text = re.sub(r"^:::.*$", "", text, flags=re.M)                      # image and moniker lines
    text = re.sub(r"^> \[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$", "", text, flags=re.M)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text

def sections(text, title):
    """Split on ## and ### headings and keep the heading path."""
    out, h2, h3, buf = [], None, None, []
    def flush():
        body = "\n".join(buf).strip()
        if body:
            path = " > ".join(p for p in (title, h2, h3) if p)
            out.append((path, body))
    for line in text.split("\n"):
        m = re.match(r"^(#{1,3}) (.*)", line)
        if m:
            flush(); buf = []
            level, name = len(m.group(1)), m.group(2).strip()
            if level == 1: title = name; h2 = h3 = None
            elif level == 2: h2, h3 = name, None
            else: h3 = name
        else:
            buf.append(line)
    flush()
    return out

def split_section(body):
    """Pack whole paragraphs up to MAX_WORDS; long paragraphs fall back to sentences."""
    pieces = []
    for para in re.split(r"\n\s*\n", body):
        if len(para.split()) <= MAX_WORDS:
            pieces.append(para)
        else:
            pieces += re.split(r"(?<=[.!?])\s+", para)
    chunks, cur = [], []
    for p in pieces:
        if cur and len(" ".join(cur).split()) + len(p.split()) > MAX_WORDS:
            chunks.append("\n\n".join(cur))
            tail = " ".join(" ".join(cur).split()[-OVERLAP_WORDS:])   # overlap
            cur = [tail]
        cur.append(p)
    if cur:
        chunks.append("\n\n".join(cur))
    return chunks

all_chunks = []
for path in sorted(glob.glob(os.path.join(DOCS_DIR, "*.md"))):
    raw = open(path, encoding="utf-8").read()
    title = re.search(r"^title:\s*(.*)$", raw, flags=re.M).group(1).strip()
    for heading_path, body in sections(clean(raw), title):
        for i, chunk in enumerate(split_section(body)):
            all_chunks.append({
                "source": os.path.basename(path),
                "heading": heading_path,
                "chunk_index": i,
                "text": heading_path + "\n\n" + chunk,   # heading goes into the embedded text
            })

sizes = [len(c["text"].split()) for c in all_chunks]
print(len(all_chunks), "chunks; words min/avg/max:", min(sizes), sum(sizes)//len(sizes), max(sizes))
print("INCLUDE left:", sum("!INCLUDE" in c["text"] for c in all_chunks))
print(all_chunks[0]["heading"]); print(all_chunks[0]["text"][:500])
